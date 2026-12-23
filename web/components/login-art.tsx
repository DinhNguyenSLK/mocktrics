export function LoginArt() {
  return (
    <svg className="login-art" viewBox="0 0 560 320" fill="none" aria-hidden>
      <defs>
        <linearGradient id="glass" x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#236865" />
          <stop offset="1" stopColor="#0c373c" />
        </linearGradient>
        <linearGradient id="mint" x1="0" y1="0" x2=".9" y2="1">
          <stop stopColor="#b3ffe3" />
          <stop offset="1" stopColor="#53cbae" />
        </linearGradient>
        <pattern id="dots" width="17" height="17" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1" fill="#baf9e4" opacity=".2" />
        </pattern>
      </defs>
      <rect width="560" height="320" fill="url(#dots)" />
      <g stroke="#8ce5ce" opacity=".32">
        <ellipse
          cx="276"
          cy="160"
          rx="243"
          ry="100"
          transform="rotate(-19 276 160)"
        />
        <ellipse cx="276" cy="160" rx="204" ry="145" strokeDasharray="4 7" />
      </g>
      <g fill="#88fbd6">
        <circle cx="76" cy="150" r="5" />
        <circle cx="485" cy="95" r="4" />
        <path d="M408 10l4 13 13 4-13 4-4 13-4-13-13-4 13-4zM112 235l3 9 9 3-9 3-3 9-3-9-9-3 9-3z" />
      </g>
      <g transform="rotate(-9 246 157)">
        <rect
          x="136"
          y="39"
          width="208"
          height="235"
          rx="20"
          fill="url(#glass)"
          stroke="#5eb7a5"
        />
        <rect x="153" y="56" width="174" height="201" rx="13" fill="#e4fff6" />
        <circle cx="200" cy="105" r="29" fill="#a1e6d1" />
        <g fill="#176259">
          <circle cx="200" cy="99" r="10" />
          <path d="M182 123q1-14 18-14t18 14a29 29 0 0 1-36 0" />
        </g>
        <path
          d="M245 95h57m-57 17h39M176 158h126M176 181h106M176 204h90"
          stroke="#72bba9"
          strokeWidth="7"
          strokeLinecap="round"
        />
        <path
          d="M176 230h44"
          stroke="#258270"
          strokeWidth="9"
          strokeLinecap="round"
        />
      </g>
      <g transform="rotate(8 370 177)">
        <path
          d="M294 103h142q23 0 23 23v78q0 23-23 23h-84l-38 32v-32h-20q-22 0-22-23v-78q0-23 22-23Z"
          fill="url(#mint)"
          stroke="#dcfff3"
        />
        {[12, 28, 50, 25, 64, 84, 47, 22, 56, 35, 15].map((h, i) => (
          <path
            key={i}
            d={`M${305 + i * 12} ${165 - h / 2}v${h}`}
            stroke="#105751"
            strokeWidth="6"
            strokeLinecap="round"
          />
        ))}
      </g>
    </svg>
  );
}
