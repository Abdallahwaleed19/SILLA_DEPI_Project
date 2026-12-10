export default function SillaLogo({ size = 38, className = "" }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="sillaBg" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1B4D38" />
          <stop offset="100%" stopColor="#102C20" />
        </linearGradient>
        <linearGradient id="sillaGold" x1="12" y1="42" x2="52" y2="47" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F39C28" />
          <stop offset="100%" stopColor="#F7BA5B" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="18" fill="url(#sillaBg)" />
      {/* Serving Cloche / Dish Dome */}
      <path d="M16 39.5C16 30.94 23.16 24 32 24C40.84 24 48 30.94 48 39.5H16Z" fill="#FBF9F0" />
      {/* Cloche Handle */}
      <circle cx="32" cy="20" r="3.4" fill="#F39C28" />
      {/* Serving Plate Base */}
      <rect x="12" y="42" width="40" height="5" rx="2.5" fill="url(#sillaGold)" />
      {/* Digital Steam / Aroma Pulses */}
      <path d="M23 17.5C23 15 25.2 13.5 25.2 11" stroke="#6E9434" strokeWidth="2.6" strokeLinecap="round" />
      <path d="M32 13V9" stroke="#F39C28" strokeWidth="2.6" strokeLinecap="round" />
      <path d="M41 17.5C41 15 38.8 13.5 38.8 11" stroke="#6E9434" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}
