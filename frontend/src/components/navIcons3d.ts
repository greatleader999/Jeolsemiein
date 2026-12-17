/**
 * TechMentor-style 2D Monochrome -> 3D Glossy Color Hover Icon Slots for Navigation Menu.
 * Uses unique gradient/filter IDs per prefix ("d-" desktop / "m-" mobile) so hidden & visible navs never collide.
 */

function defsBlock(p: string): string {
  return `
  <defs>
    <linearGradient id="${p}-sky" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#93C5FD"/>
      <stop offset="45%" stop-color="#3B82F6"/>
      <stop offset="100%" stop-color="#1D4ED8"/>
    </linearGradient>
    <linearGradient id="${p}-teal" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#5EEAD4"/>
      <stop offset="48%" stop-color="#14B8A6"/>
      <stop offset="100%" stop-color="#0F766E"/>
    </linearGradient>
    <linearGradient id="${p}-amber" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FDE68A"/>
      <stop offset="48%" stop-color="#F59E0B"/>
      <stop offset="100%" stop-color="#B45309"/>
    </linearGradient>
    <linearGradient id="${p}-coral" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FDA4AF"/>
      <stop offset="50%" stop-color="#F43F5E"/>
      <stop offset="100%" stop-color="#BE123C"/>
    </linearGradient>
    <linearGradient id="${p}-steel" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#F1F5F9"/>
      <stop offset="55%" stop-color="#94A3B8"/>
      <stop offset="100%" stop-color="#475569"/>
    </linearGradient>
    <radialGradient id="${p}-shine" cx="30%" cy="25%" r="65%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.72"/>
      <stop offset="55%" stop-color="#FFFFFF" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </radialGradient>
    <filter id="${p}-glow" x="-25%" y="-25%" width="150%" height="150%">
      <feDropShadow dx="0" dy="1.4" stdDeviation="1.4" flood-color="#020617" flood-opacity="0.55"/>
    </filter>
  </defs>`;
}

function render3dBody(name: string, p: string): string {
  switch (name) {
    case 'dashboard':
      return `
        <rect x="2.5" y="2.5" width="8.5" height="10.5" rx="2.4" fill="url(#${p}-sky)"/>
        <rect x="13" y="2.5" width="8.5" height="6.2" rx="2" fill="url(#${p}-teal)"/>
        <rect x="13" y="10.8" width="8.5" height="10.7" rx="2.4" fill="url(#${p}-amber)"/>
        <rect x="2.5" y="15.2" width="8.5" height="6.3" rx="2" fill="url(#${p}-steel)"/>
        <rect x="2.5" y="2.5" width="8.5" height="10.5" rx="2.4" fill="url(#${p}-shine)"/>
        <rect x="13" y="10.8" width="8.5" height="10.7" rx="2.4" fill="url(#${p}-shine)"/>`;

    case 'ledger':
      return `
        <path d="M5 2.5h14a2 2 0 0 1 2 2v16.8l-2.3-1.4-2.3 1.4-2.2-1.4-2.2 1.4-2.2-1.4-2.3 1.4-2.5-1.4V4.5a2 2 0 0 1 2-2Z" fill="url(#${p}-steel)"/>
        <path d="M5 2.5h14a2 2 0 0 1 2 2v16.8l-2.3-1.4-2.3 1.4-2.2-1.4-2.2 1.4-2.2-1.4-2.3 1.4-2.5-1.4V4.5a2 2 0 0 1 2-2Z" fill="url(#${p}-shine)"/>
        <rect x="7.5" y="6.5" width="9" height="2" rx="1" fill="url(#${p}-sky)"/>
        <rect x="7.5" y="10.5" width="9" height="2" rx="1" fill="url(#${p}-teal)"/>
        <rect x="7.5" y="14.5" width="5.5" height="2" rx="1" fill="url(#${p}-amber)"/>`;

    case 'payroll':
      return `
        <rect x="2.5" y="5.5" width="18" height="15" rx="3.2" fill="url(#${p}-teal)"/>
        <path d="M5 5.5V4.4A2 2 0 0 1 7 2.5h11a1.5 1.5 0 0 1 1.5 1.5v1.5Z" fill="url(#${p}-amber)"/>
        <rect x="2.5" y="5.5" width="18" height="15" rx="3.2" fill="url(#${p}-shine)"/>
        <rect x="13.5" y="10.5" width="8" height="5.2" rx="2.2" fill="url(#${p}-amber)"/>
        <circle cx="16.5" cy="13.1" r="1.2" fill="#FFFBEB"/>`;

    case 'hr':
      return `
        <circle cx="9.2" cy="7.5" r="3.4" fill="url(#${p}-teal)"/>
        <circle cx="9.2" cy="7.5" r="3.4" fill="url(#${p}-shine)"/>
        <circle cx="16.4" cy="8.8" r="2.5" fill="url(#${p}-amber)"/>
        <path d="M2.6 19.6a6.6 6.6 0 0 1 13.2 0Z" fill="url(#${p}-sky)"/>
        <path d="M2.6 19.6a6.6 6.6 0 0 1 13.2 0Z" fill="url(#${p}-shine)"/>
        <path d="M15.2 19.6h6.2a4.6 4.6 0 0 0-5.4-4.5" stroke="url(#${p}-amber)" stroke-width="2.1" stroke-linecap="round" fill="none"/>`;

    case 'expenses':
      return `
        <rect x="2.2" y="4.8" width="19.6" height="14.4" rx="3" fill="url(#${p}-sky)"/>
        <rect x="2.2" y="4.8" width="19.6" height="14.4" rx="3" fill="url(#${p}-shine)"/>
        <rect x="2.2" y="8.4" width="19.6" height="3" fill="url(#${p}-teal)"/>
        <rect x="5" y="13.6" width="5.2" height="2.6" rx="0.9" fill="url(#${p}-amber)"/>
        <circle cx="17.2" cy="14.9" r="1.5" fill="#FFFBEB" fill-opacity="0.9"/>`;

    case 'rates':
      return `
        <path d="M12 2.2 20 5.4v6.2c0 5.3-3.4 9.1-8 10.6-4.6-1.5-8-5.3-8-10.6V5.4L12 2.2Z" fill="url(#${p}-sky)"/>
        <path d="M12 2.2 20 5.4v6.2c0 5.3-3.4 9.1-8 10.6-4.6-1.5-8-5.3-8-10.6V5.4L12 2.2Z" fill="url(#${p}-shine)"/>
        <path d="m8.6 12.1 2.3 2.4 4.7-4.9" stroke="#FFFFFF" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`;

    case 'grants':
      return `
        <path d="M5.5 3.6A2.1 2.1 0 0 1 7.6 1.5h8.8a2.1 2.1 0 0 1 2.1 2.1v17.8l-6.5-4-6.5 4V3.6Z" fill="url(#${p}-amber)"/>
        <path d="M5.5 3.6A2.1 2.1 0 0 1 7.6 1.5h8.8a2.1 2.1 0 0 1 2.1 2.1v17.8l-6.5-4-6.5 4V3.6Z" fill="url(#${p}-shine)"/>
        <circle cx="12" cy="8.5" r="2.3" fill="#FFFBEB" fill-opacity="0.9"/>`;

    case 'workflow':
      return `
        <path d="M6.5 8.5v9.5a2 2 0 0 0 2 2h4.5M17.5 15.5V7" stroke="url(#${p}-steel)" stroke-width="2.4" stroke-linecap="round" fill="none"/>
        <circle cx="6.5" cy="6.2" r="3.4" fill="url(#${p}-teal)"/>
        <circle cx="6.5" cy="6.2" r="3.4" fill="url(#${p}-shine)"/>
        <circle cx="17.5" cy="6.2" r="2.7" fill="url(#${p}-amber)"/>
        <circle cx="17.5" cy="17.8" r="3.4" fill="url(#${p}-sky)"/>
        <circle cx="17.5" cy="17.8" r="3.4" fill="url(#${p}-shine)"/>`;

    case 'sales':
      return `
        <rect x="3" y="13.5" width="4" height="7.5" rx="1.3" fill="url(#${p}-steel)"/>
        <rect x="9.5" y="9.5" width="4" height="11.5" rx="1.3" fill="url(#${p}-teal)"/>
        <rect x="16" y="4.5" width="4" height="16.5" rx="1.3" fill="url(#${p}-sky)"/>
        <path d="m3.5 11.5 5-4.5 3.8 3.2L19.5 3.5" stroke="#FDE68A" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
        <circle cx="19.5" cy="3.5" r="1.9" fill="url(#${p}-amber)"/>`;

    case 'engineering':
      return `
        <polygon points="12,14 21,18.2 12,22 3,18.2" fill="url(#${p}-steel)"/>
        <polygon points="12,9 21,13.2 12,17 3,13.2" fill="url(#${p}-teal)"/>
        <polygon points="12,2.8 21,7.4 12,12 3,7.4" fill="url(#${p}-sky)"/>
        <polygon points="12,2.8 21,7.4 12,12 3,7.4" fill="url(#${p}-shine)"/>`;

    case 'production':
      return `
        <path d="M2.5 20.5a1.5 1.5 0 0 0 1.5 1h16a1.5 1.5 0 0 0 1.5-1V8.5l-6.5 4.2V8.5l-6.5 4.2V4a1.5 1.5 0 0 0-1.5-1.5H4A1.5 1.5 0 0 0 2.5 4v16.5Z" fill="url(#${p}-sky)"/>
        <path d="M2.5 20.5a1.5 1.5 0 0 0 1.5 1h16a1.5 1.5 0 0 0 1.5-1V8.5l-6.5 4.2V8.5l-6.5 4.2V4a1.5 1.5 0 0 0-1.5-1.5H4A1.5 1.5 0 0 0 2.5 4v16.5Z" fill="url(#${p}-shine)"/>
        <rect x="6" y="15.5" width="2.6" height="3" rx="0.7" fill="url(#${p}-amber)"/>
        <rect x="10.7" y="15.5" width="2.6" height="3" rx="0.7" fill="url(#${p}-amber)"/>
        <rect x="15.4" y="15.5" width="2.6" height="3" rx="0.7" fill="url(#${p}-amber)"/>`;

    case 'purchasing':
      return `
        <path d="M2.2 3.2h2.4l2.7 11.4a1.8 1.8 0 0 0 1.8 1.4h8.8a1.8 1.8 0 0 0 1.8-1.4l1.5-6.6H6.2" fill="url(#${p}-amber)" stroke="url(#${p}-amber)" stroke-width="1.2" stroke-linejoin="round"/>
        <path d="M6.2 8h15l-1.5 6.6a1.8 1.8 0 0 1-1.8 1.4H9.1a1.8 1.8 0 0 1-1.8-1.4L6.2 8Z" fill="url(#${p}-shine)"/>
        <circle cx="9.2" cy="19.6" r="2" fill="url(#${p}-sky)"/>
        <circle cx="17.8" cy="19.6" r="2" fill="url(#${p}-sky)"/>`;

    case 'inventory':
      return `
        <polygon points="12,2.5 20.8,7.2 12,12 3.2,7.2" fill="url(#${p}-amber)"/>
        <polygon points="12,2.5 20.8,7.2 12,12 3.2,7.2" fill="url(#${p}-shine)"/>
        <polygon points="3.2,7.2 12,12 12,21.5 3.2,16.8" fill="url(#${p}-sky)"/>
        <polygon points="20.8,7.2 12,12 12,21.5 20.8,16.8" fill="url(#${p}-teal)"/>`;

    case 'quality':
      return `
        <rect x="2.8" y="2.8" width="18.4" height="18.4" rx="4.5" fill="url(#${p}-teal)"/>
        <rect x="2.8" y="2.8" width="18.4" height="18.4" rx="4.5" fill="url(#${p}-shine)"/>
        <path d="m7.5 12.2 3 3.1 6-6.2" stroke="#FFFFFF" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`;

    case 'asService':
      return `
        <path d="M15.4 5.2a4.8 4.8 0 0 0-5.6 5.9l-6 6a2.1 2.1 0 1 0 3 3l6-6a4.8 4.8 0 0 0 5.9-5.6l-2.6 2.6-2.4-.7-.7-2.4 2.4-2.8Z" fill="url(#${p}-sky)"/>
        <path d="M15.4 5.2a4.8 4.8 0 0 0-5.6 5.9l-6 6a2.1 2.1 0 1 0 3 3l6-6a4.8 4.8 0 0 0 5.9-5.6l-2.6 2.6-2.4-.7-.7-2.4 2.4-2.8Z" fill="url(#${p}-shine)"/>
        <circle cx="17.5" cy="17.5" r="3" fill="url(#${p}-coral)"/>`;

    case 'mdm':
      return `
        <path d="M4 13v4.4C4 19.4 7.6 21 12 21s8-1.6 8-3.6V13c0 2-3.6 3.6-8 3.6S4 15 4 13Z" fill="url(#${p}-teal)"/>
        <path d="M4 7.6v4.6c0 2 3.6 3.6 8 3.6s8-1.6 8-3.6V7.6c0 2-3.6 3.6-8 3.6S4 9.6 4 7.6Z" fill="url(#${p}-sky)"/>
        <ellipse cx="12" cy="6.4" rx="8" ry="3.4" fill="url(#${p}-amber)"/>
        <ellipse cx="12" cy="6.4" rx="8" ry="3.4" fill="url(#${p}-shine)"/>`;

    case 'settings':
    default:
      return `
        <path d="M10.3 2.4h3.4l.7 2.1a6.9 6.9 0 0 1 1.7.7l2-.9 2.4 2.4-.9 2c.3.5.5 1.1.7 1.7l2.1.7v3.4l-2.1.7a6.9 6.9 0 0 1-.7 1.7l.9 2-2.4 2.4-2-.9c-.5.3-1.1.5-1.7.7l-.7 2.1h-3.4l-.7-2.1a6.9 6.9 0 0 1-1.7-.7l-2 .9-2.4-2.4.9-2a6.9 6.9 0 0 1-.7-1.7l-2.1-.7v-3.4l2.1-.7c.2-.6.4-1.2.7-1.7l-.9-2 2.4-2.4 2 .9c.5-.3 1.1-.5 1.7-.7l.7-2.1Z" fill="url(#${p}-steel)"/>
        <path d="M10.3 2.4h3.4l.7 2.1a6.9 6.9 0 0 1 1.7.7l2-.9 2.4 2.4-.9 2c.3.5.5 1.1.7 1.7l2.1.7v3.4l-2.1.7a6.9 6.9 0 0 1-.7 1.7l.9 2-2.4 2.4-2-.9c-.5.3-1.1.5-1.7.7l-.7 2.1h-3.4l-.7-2.1a6.9 6.9 0 0 1-1.7-.7l-2 .9-2.4-2.4.9-2a6.9 6.9 0 0 1-.7-1.7l-2.1-.7v-3.4l2.1-.7c.2-.6.4-1.2.7-1.7l-.9-2 2.4-2.4 2 .9c.5-.3 1.1-.5 1.7-.7l.7-2.1Z" fill="url(#${p}-shine)"/>
        <circle cx="12" cy="12" r="3.4" fill="url(#${p}-sky)"/>`;
  }
}

export function svg3dNavIcon(iconName: string, size: number, idPrefix: string): string {
  const p = `${idPrefix}-${iconName}`;
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" class="shrink-0" aria-hidden="true">${defsBlock(p)}<g filter="url(#${p}-glow)">${render3dBody(iconName, p)}</g></svg>`;
}

export function renderNavIconSlot(iconName: string, monochromeSvg: string, size: number, idPrefix: string): string {
  const slotSize = size + 2;
  return `<span class="nav-icon-slot" style="width:${slotSize}px;height:${slotSize}px" aria-hidden="true"><span class="nav-icon-rest">${monochromeSvg}</span><span class="nav-icon-3d">${svg3dNavIcon(iconName, slotSize, idPrefix)}</span></span>`;
}
