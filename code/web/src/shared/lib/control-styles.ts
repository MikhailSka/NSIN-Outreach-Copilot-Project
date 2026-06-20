// Shared control class strings so native controls (e.g. <select>) match the
// Input/Textarea primitives without each feature hand-rolling its own string.

/**
 * The canonical <select> class — the UI-kit field geometry (10px radius, opaque dark
 * surface so the option list reads, violet focus ring), matching the Input primitive.
 * Spread onto any native <select> so every dropdown looks identical across the app.
 */
export const selectClassName =
  "block w-full rounded-full border border-line-strong bg-surface px-4 py-2.5 text-sm font-medium text-fg transition-colors focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:bg-inset disabled:opacity-60";

/**
 * The tone <select> styled as the UI-kit `.tone-seg` segmented control — a pill track
 * (full radius, translucent inset glass, hairline violet border) with a violet chevron,
 * matching the kit's tone selector geometry while staying a native <select>. The opaque
 * surface keeps the native option list readable on the dark canvas.
 */
export const toneSegSelectClassName =
  "block w-full cursor-pointer appearance-none rounded-full border border-line bg-surface bg-[length:16px] bg-[right_0.875rem_center] bg-no-repeat py-[7px] pl-4 pr-9 text-[12.5px] font-semibold text-fg transition-colors focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:bg-inset disabled:opacity-60 bg-[image:url('data:image/svg+xml;utf8,<svg%20xmlns=%22http://www.w3.org/2000/svg%22%20width=%2216%22%20height=%2216%22%20fill=%22none%22%20stroke=%22%23A39FC9%22%20stroke-width=%222%22%20stroke-linecap=%22round%22%20stroke-linejoin=%22round%22><path%20d=%22M6%209l6%206%206-6%22/></svg>')]";

/** Checkbox class — hairline border, violet checked state + focus ring. */
export const checkboxClassName =
  "h-4 w-4 rounded-[5px] border-line bg-inset accent-[#7c5cff] focus-visible:ring-2 focus-visible:ring-accent";
