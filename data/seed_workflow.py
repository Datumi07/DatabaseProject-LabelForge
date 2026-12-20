"""Simulate annotation and two releases on a freshly imported demo dataset."""
from backend.releases import compare_versions, export_version, publish_version
from data.import_dataset import PROJECT, DATASET, connect, options, rows


def scenarios(cur, root, project, dataset):
    cur.execute("SELECT label_name,label_id FROM Label WHERE project_id=%s", (project,))
    catalog = dict(cur.fetchall())
    names = {k: name for k, _, name, _ in rows(root/"labels.csv", "label_id project_id label_name is_active")}
    if set(names.values()) != set(catalog) or len(catalog) < 2:
        raise ValueError("Expected the imported label catalog with at least two labels")
    cur.execute("SELECT file_path,file_sha256,image_no FROM Image WHERE dataset_id=%s", (dataset,))
    images = {(p, h.hex()): i for p, h, i in cur.fetchall()}
    mapping = {(d, n): images[path, digest] for d, n, path, digest in
               rows(root/"images.csv", "dataset_id image_no file_path file_sha256")}
    if len(mapping) != len(images):
        raise ValueError("Bundle differs from database")
    cur.execute("SELECT image_no,verified_label_id FROM ReferenceItem WHERE dataset_id=%s", (dataset,))
    refs = dict(cur.fetchall())
    if refs != {mapping[d, n]: catalog[names[k]] for d, n, k in
                rows(root/"private/reference_items.csv", "dataset_id image_no verified_label_id")}:
        raise ValueError("Reference list changed after import")
    answers = {}
    for d, n, k, name, _, _ in rows(root/"private/source.csv",
                                    "dataset_id image_no proposed_label_id label_name file box_line"):
        i = mapping[d, n]
        if i in answers or names[k] != name:
            raise ValueError("Inconsistent source metadata")
        answers[i] = refs.get(i, catalog[name])
    regular = sorted(set(images.values()) - refs.keys())
    if len(answers) != len(mapping) or len(regular) < 12:
        raise ValueError("Need one source row per image and at least 12 non-reference images")
    return regular, sorted(refs), answers, sorted(catalog.values())


def simulate(db, cur, root):
    cur.execute("""SELECT p.project_id,d.dataset_id FROM Project p JOIN Dataset d USING(project_id)
                   WHERE p.name=%s AND d.name=%s AND d.last_version_no=0 AND p.audit_rate=0""",
                (PROJECT, DATASET))
    projects = cur.fetchall()
    if len(projects) != 1:
        raise ValueError("Expected one fresh import. Do not reseed an existing demo.")
    project, dataset = projects[0]
    cur.execute("SELECT EXISTS(SELECT 1 FROM AppUser) OR EXISTS(SELECT 1 FROM Assignment)")
    if cur.fetchone()[0]:
        raise ValueError("Already seeded or in use. Use a fresh demo database.")
    regular, refs, answers, labels = scenarios(cur, root, project, dataset)
    users = []
    db.start_transaction()
    try:
        for name, role in [("manager", "MANAGER"), ("alice", "ANNOTATOR"), ("bao", "ANNOTATOR"),
                           ("chi", "ANNOTATOR"), ("reviewer", "REVIEWER")]:
            # Fixtures have no usable login credentials.
            cur.execute("INSERT INTO AppUser(email,password_hash) VALUES(%s,'!')", (name+"@example.invalid",))
            users.append(cur.lastrowid)
            cur.execute("INSERT INTO ProjectMember VALUES(%s,%s,%s)", (project, users[-1], role))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    manager, a, b, replacement, reviewer = users

    def call(proc, image, *args):
        params = (dataset, image, *args)
        cur.execute(f"CALL sp_{proc}({','.join(['%s']*len(params))})", params)
        while cur.nextset():
            pass

    def resolve(image, label):
        cur.execute("SELECT case_no FROM ReviewCase WHERE dataset_id=%s AND image_no=%s AND open_marker=1",
                    (dataset, image))
        call("resolve_review", image, reviewer, cur.fetchone()[0], label, "Simulated sign verification")

    def annotate(image, mode):
        label = answers[image]
        other = labels[(labels.index(label)+1) % len(labels)]
        call("assign_pair", image, manager, a, b)
        if mode == "replace":
            call("reassign", image, manager, 2, replacement, "Schedule change")
        cur.execute("""SELECT assignment_id,annotator_id FROM Assignment
                       WHERE dataset_id=%s AND image_no=%s AND live_marker=1 ORDER BY slot_no""",
                    (dataset, image))
        (x, first), (y, second) = cur.fetchall()
        if mode == "vacant":
            call("cancel_assignment", image, manager, y, "Unavailable")
            return
        if mode == "assigned":
            return
        call("submit_annotation", image, first, x, other if mode == "correct" else label)
        if mode == "partial":
            return
        call("submit_annotation", image, second, y, other if mode in ("dispute", "open", "correct") else label)
        if mode in ("dispute", "audit"):
            resolve(image, label)

    # Exercise both routing extremes deterministically in this demo project.
    for image in refs:
        annotate(image, "normal")
    cur.execute("UPDATE Project SET audit_rate=1 WHERE project_id=%s", (project,))
    try:
        annotate(regular[0], "audit")
    finally:
        cur.execute("UPDATE Project SET audit_rate=0 WHERE project_id=%s", (project,))
    for idx, image in enumerate(regular[1:-1], 1):
        mode = {1: "correct", 2: "replace", 3: "normal", 4: "open", 5: "partial",
                6: "assigned", 7: "vacant"}.get(idx % 40, "dispute" if idx % 7 == 0 else "normal")
        if idx > 1 and mode == "correct":
            mode = "normal"
        annotate(image, mode)
    v1 = publish_version(db, dataset, manager)
    original = export_version(db, dataset, v1, manager)
    call("reopen_review", regular[1], reviewer, "Simulated incorrect agreement")
    resolve(regular[1], answers[regular[1]])
    call("reopen_review", regular[3], reviewer, "Pending inspection")
    annotate(regular[-1], "normal")
    v2 = publish_version(db, dataset, manager)
    changes = compare_versions(db, dataset, v1, v2, manager)
    expected = {regular[1]: "CHANGED", regular[3]: "REMOVED", regular[-1]: "ADDED"}
    if {c.image_no: c.kind for c in changes} != expected or export_version(db, dataset, v1, manager) != original:
        raise RuntimeError("Release verification failed")
    cur.execute("SELECT COUNT(*) FROM VersionItem JOIN ReferenceItem USING(dataset_id,image_no)")
    if cur.fetchone()[0]:
        raise RuntimeError("Published reference item")
    cur.execute("UPDATE Project SET audit_rate=0.10 WHERE project_id=%s", (project,))
    cur.execute("SELECT workflow_status,COUNT(*) FROM ImageWorkflow WHERE dataset_id=%s GROUP BY workflow_status",
                (dataset,))
    print(dict(cur.fetchall()))
    print(f"Verified V{v1} -> V{v2}: {expected}. V1 bytes unchanged. No references published.")


if __name__ == "__main__":
    args = options()
    with connect(args) as db, db.cursor() as cur:
        cur.execute("SELECT GET_LOCK(CONCAT('lf:',MD5(DATABASE())),0)")
        if cur.fetchone()[0] != 1:
            raise RuntimeError("Demo database is busy")
        simulate(db, cur, args.bundle)
