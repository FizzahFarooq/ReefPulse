/** Date for display, in the user's locale. Accepts YYYY-MM-DD or a full ISO timestamp. */
export function formatDate(iso) {
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}
