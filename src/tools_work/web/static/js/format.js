// Small formatting helpers shared by the UI modules.

export const fmtSize = (n) =>
  n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(2)} MB`;

export const extOf = (name) => (name.match(/\.[^.]+$/) || [''])[0].toLowerCase();

/** "folder/a.png" + "a.webp" -> "folder/a.webp" */
export const withDir = (path, filename) =>
  (path.includes('/') ? path.slice(0, path.lastIndexOf('/') + 1) : '') + filename;
