import { photos, photoUrl, fileName } from "./photos";
export function Sign({ id, no }: { id: number; no: number }) {
  if (photos)
    return (
      <img
        className="sign-photo"
        key={no}
        src={photoUrl(no)}
        alt={fileName(no)}
      />
    );
  const speed = (
    { 2: 50, 6: 30, 9: 60, 10: 80, 11: 40 } as Record<number, number>
  )[id];
  const red = "#df2937",
    blue = "#1355ac";
  return (
    <svg viewBox="0 0 108 108" width="100%" aria-label="Traffic sign sample">
      <circle cx="54" cy="54" r="51" fill="white" />
      {id === 4 ? (
        <>
          <path fill={red} d="M33 4H75L104 33V75L75 104H33L4 75V33Z" />
          <text
            fill="white"
            x="54"
            y="65"
            fontSize="32"
            fontWeight="900"
            textAnchor="middle"
          >
            STOP
          </text>
        </>
      ) : speed ? (
        <>
          <circle
            cx="54"
            cy="54"
            r="45"
            fill="white"
            stroke={red}
            strokeWidth="10"
          />
          <text
            x="54"
            y="73"
            textAnchor="middle"
            fontWeight="800"
            fontSize="54"
          >
            {speed}
          </text>
        </>
      ) : id === 0 ? (
        <>
          <circle cx="54" cy="54" r="50" fill={red} />
          <path fill="white" d="M16 45H92V63H16Z" />
        </>
      ) : id === 1 || id === 5 ? (
        <>
          <circle
            cx="54"
            cy="54"
            r="45"
            fill={blue}
            stroke={red}
            strokeWidth="10"
          />
          <path
            stroke={red}
            strokeWidth="9"
            d={id === 1 ? "M22 22L86 86" : "M22 22L86 86M22 86L86 22"}
          />
        </>
      ) : (
        <>
          <circle cx="54" cy="54" r="50" fill={blue} />
          <path
            transform={
              "rotate(" + (id === 3 ? 90 : id === 8 ? -90 : 0) + " 54 54)"
            }
            fill="white"
            d="M54 15L85 52H66V90H42V52H23Z"
          />
        </>
      )}
    </svg>
  );
}
