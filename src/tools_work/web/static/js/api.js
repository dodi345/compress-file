// Talks to the backend API (src/tools_work/web/api.py). Nothing else calls fetch().

export class ApiError extends Error {}

/** -> [{name, title, accepts: [".jpg", ...]}] */
export async function fetchTools() {
  const res = await fetch('/api/tools');
  if (!res.ok) throw new ApiError(`could not load tools (HTTP ${res.status})`);
  return (await res.json()).tools;
}

/**
 * Send one file and the tool's settings form; returns the processed file.
 * -> {blob, filename, status: "ok"|"kept", note}
 */
export async function processFile(tool, file, settingsForm) {
  const body = new FormData(settingsForm);
  body.append('file', file, file.name);
  let res;
  try {
    res = await fetch(`/api/tools/${encodeURIComponent(tool)}`, { method: 'POST', body });
  } catch {
    throw new ApiError('server not running — start it with: tools-work web');
  }
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try { message = (await res.json()).error || message; } catch { /* not JSON */ }
    throw new ApiError(message);
  }
  return {
    blob: await res.blob(),
    filename: decodeURIComponent(res.headers.get('X-Filename') || file.name),
    status: res.headers.get('X-Status') === 'kept' ? 'kept' : 'ok',
    note: decodeURIComponent(res.headers.get('X-Note') || ''),
  };
}
