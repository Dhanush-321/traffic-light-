export type AppView = "home" | "report" | "dashboard" | "simulator";

interface HeroLandingProps {
  onNavigate: (view: AppView) => void;
}

export function HeroLanding({ onNavigate }: HeroLandingProps) {
  return (
    <section className="hero" aria-label="PoleWatch overview">
      <div className="hero__backdrop" aria-hidden="true">
        <div className="hero__stars" />
        <div className="hero__grid" />
        {/* Detailed dark planetary Earth horizon spanning beneath the headline */}
        <svg
          className="hero__horizon"
          viewBox="0 0 1440 400"
          preserveAspectRatio="xMidYMax slice"
        >
          <defs>
            <clipPath id="pwEarthClip">
              <path d="M -160 250 Q 430 16 1560 328 L 1560 410 L -160 410 Z" />
            </clipPath>

            {/* Outer atmospheric glow scattering into space */}
            <radialGradient id="pwPlanetAtmo" cx="32%" cy="108%" r="78%">
              <stop offset="0%" stopColor="#93C5FD" stopOpacity="0.42" />
              <stop offset="30%" stopColor="#38BDF8" stopOpacity="0.18" />
              <stop offset="58%" stopColor="#1D4ED8" stopOpacity="0.07" />
              <stop offset="100%" stopColor="#05070A" stopOpacity="0" />
            </radialGradient>

            {/* Deep ocean & dark-side planetary body */}
            <radialGradient id="pwEarthBase" cx="30%" cy="22%" r="78%">
              <stop offset="0%" stopColor="#1D3552" stopOpacity="1" />
              <stop offset="28%" stopColor="#102136" stopOpacity="1" />
              <stop offset="62%" stopColor="#08121E" stopOpacity="1" />
              <stop offset="100%" stopColor="#04070C" stopOpacity="1" />
            </radialGradient>

            {/* Bright sunlit horizon rim */}
            <linearGradient id="pwLimbRim" x1="0%" y1="60%" x2="100%" y2="85%">
              <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.18" />
              <stop offset="22%" stopColor="#E0F2FE" stopOpacity="0.95" />
              <stop offset="44%" stopColor="#7DD3FC" stopOpacity="0.8" />
              <stop offset="72%" stopColor="#2F81F7" stopOpacity="0.38" />
              <stop offset="100%" stopColor="#0EA5E9" stopOpacity="0.08" />
            </linearGradient>

            {/* Soft terminator fade across bottom right */}
            <linearGradient id="pwTerminator" x1="25%" y1="15%" x2="78%" y2="95%">
              <stop offset="0%" stopColor="#7DD3FC" stopOpacity="0.14" />
              <stop offset="40%" stopColor="#0B1626" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#030509" stopOpacity="0.86" />
            </linearGradient>

            {/* Cloud swirl shading */}
            <linearGradient id="pwCloudWash" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#BAE6FD" stopOpacity="0.34" />
              <stop offset="55%" stopColor="#60A5FA" stopOpacity="0.12" />
              <stop offset="100%" stopColor="#0F172A" stopOpacity="0" />
            </linearGradient>

            <filter id="pwLimbBlur" x="-10%" y="-40%" width="120%" height="180%">
              <feGaussianBlur stdDeviation="12" />
            </filter>

            <filter id="pwSoftBlur" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="7" />
            </filter>

            <filter id="pwEarthClouds" x="0%" y="0%" width="100%" height="100%">
              <feTurbulence
                type="fractalNoise"
                baseFrequency="0.014 0.036"
                numOctaves="4"
                seed="11"
                result="noise"
              />
              <feColorMatrix
                type="matrix"
                in="noise"
                values="
                  0.1 0 0 0 0.55
                  0 0.25 0 0 0.72
                  0 0 0.45 0 0.92
                  0 0 0 0.42 -0.14"
              />
            </filter>
          </defs>

          {/* Outer atmospheric halo */}
          <rect x="0" y="0" width="1440" height="400" fill="url(#pwPlanetAtmo)" />

          {/* Wide soft rim bloom behind horizon edge */}
          <path
            d="M -160 250 Q 430 16 1560 328"
            stroke="url(#pwLimbRim)"
            strokeWidth="28"
            strokeLinecap="round"
            fill="none"
            filter="url(#pwLimbBlur)"
            opacity="0.72"
          />

          {/* Clipped Earth surface, continents, clouds, and night-time city lights */}
          <g clipPath="url(#pwEarthClip)">
            <rect x="0" y="0" width="1440" height="400" fill="url(#pwEarthBase)" />

            {/* Subtle continental landmass silhouettes */}
            <path
              d="M 40 245 Q 150 205 260 226 Q 355 245 430 218 Q 520 190 610 226 Q 665 248 632 292 Q 555 316 452 308 Q 345 298 250 326 Q 130 356 28 318 Z"
              fill="#15283D"
              fillOpacity="0.62"
              filter="url(#pwSoftBlur)"
            />
            <path
              d="M 730 258 Q 845 215 968 238 Q 1085 260 1205 288 Q 1265 304 1230 352 Q 1110 378 960 364 Q 825 352 745 312 Z"
              fill="#122336"
              fillOpacity="0.54"
              filter="url(#pwSoftBlur)"
            />

            {/* Procedural fractal atmospheric cloud wisps */}
            <rect
              x="0"
              y="80"
              width="1440"
              height="320"
              filter="url(#pwEarthClouds)"
              opacity="0.55"
            />

            {/* Sculpted curved cloud bands sweeping along planet curvature */}
            <ellipse
              cx="320"
              cy="198"
              rx="310"
              ry="42"
              transform="rotate(-9 320 198)"
              fill="url(#pwCloudWash)"
              filter="url(#pwSoftBlur)"
            />
            <ellipse
              cx="690"
              cy="228"
              rx="280"
              ry="34"
              transform="rotate(8 690 228)"
              fill="url(#pwCloudWash)"
              filter="url(#pwSoftBlur)"
              opacity="0.72"
            />
            <ellipse
              cx="1040"
              cy="296"
              rx="260"
              ry="32"
              transform="rotate(14 1040 296)"
              fill="url(#pwCloudWash)"
              filter="url(#pwSoftBlur)"
              opacity="0.55"
            />

            {/* Delicate night-side city light clusters */}
            <g opacity="0.78">
              {[
                [214, 248, 1.3, "#FDE68A"],
                [226, 253, 1.0, "#BAE6FD"],
                [242, 244, 1.5, "#FEF3C7"],
                [258, 256, 1.1, "#FDE68A"],
                [282, 248, 1.2, "#E0F2FE"],
                [356, 238, 1.4, "#FEF3C7"],
                [370, 246, 1.0, "#7DD3FC"],
                [390, 252, 1.6, "#FDE68A"],
                [408, 244, 1.1, "#BAE6FD"],
                [432, 258, 1.2, "#FEF3C7"],
                [488, 242, 1.3, "#FDE68A"],
                [506, 250, 1.0, "#E0F2FE"],
                [524, 246, 1.5, "#FEF3C7"],
                [548, 260, 1.0, "#7DD3FC"],
                [810, 286, 1.3, "#FDE68A"],
                [828, 294, 1.1, "#BAE6FD"],
                [848, 288, 1.5, "#FEF3C7"],
                [882, 304, 1.1, "#FDE68A"],
                [938, 302, 1.3, "#E0F2FE"],
                [964, 312, 1.4, "#FEF3C7"],
              ].map(([cx, cy, r, fill], idx) => (
                <circle key={idx} cx={Number(cx)} cy={Number(cy)} r={Number(r)} fill={String(fill)} />
              ))}
            </g>

            {/* Curved inner atmospheric rim band */}
            <path
              d="M -160 250 Q 430 16 1560 328"
              stroke="#7DD3FC"
              strokeWidth="16"
              strokeOpacity="0.22"
              fill="none"
              filter="url(#pwSoftBlur)"
            />

            {/* Terminator shadow wash toward bottom-right */}
            <rect x="0" y="0" width="1440" height="400" fill="url(#pwTerminator)" />
          </g>

          {/* Crisp bright horizon rim edge */}
          <path
            d="M -160 250 Q 430 16 1560 328"
            stroke="url(#pwLimbRim)"
            strokeWidth="2.1"
            fill="none"
          />
          <path
            d="M 100 176 Q 430 58 840 168"
            stroke="#FFFFFF"
            strokeOpacity="0.55"
            strokeWidth="1"
            fill="none"
            filter="url(#pwSoftBlur)"
          />
        </svg>
      </div>

      <div className="hero__inner">
        <div className="hero__copy">
          <p className="hero__kicker">
            AI TRIAGE • SPATIAL CLUSTERING • FIELD ASSISTANCE
          </p>

          <h1 className="hero__title">
            GRID HAZARDS
            <br />
            MADE SIMPLE
          </h1>

          <p className="hero__subtitle">
            An independent college prototype built to assist KSEB field teams
            with real-time AI photo triage, spatial duplicate detection, and
            feeder clustering.
          </p>

          <div className="hero__actions">
            <button
              type="button"
              className="btn-hero btn-hero--primary"
              onClick={() => onNavigate("report")}
            >
              Report a Hazard <span aria-hidden="true">→</span>
            </button>
            <button
              type="button"
              className="btn-hero btn-hero--outline"
              onClick={() => onNavigate("dashboard")}
            >
              Operations Dashboard
            </button>
          </div>

          <p className="hero__note">
            Developed for electrical hazard field triage assistance.
          </p>
        </div>
      </div>
    </section>
  );
}
