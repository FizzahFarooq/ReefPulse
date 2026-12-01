// Client-side image checks (FR5.4). The server repeats every check; this only gives faster feedback.

export const MAX_BYTES = 20 * 1024 * 1024
export const MIN_SIDE = 512
export const ACCEPT = { 'image/jpeg': ['.jpg', '.jpeg'], 'image/png': ['.png'] }
export const RULES_TEXT = 'JPEG or PNG · up to 20 MB · at least 512 × 512 px'

/** Width/height of an image file, or null if the browser cannot decode it. */
export function readDimensions(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      resolve({ width: img.naturalWidth, height: img.naturalHeight })
      URL.revokeObjectURL(url)
    }
    img.onerror = () => {
      resolve(null)
      URL.revokeObjectURL(url)
    }
    img.src = url
  })
}

/** Returns an error message, or '' when the file is acceptable. */
export async function checkImageFile(file) {
  if (!Object.keys(ACCEPT).includes(file.type))
    return 'Only JPEG and PNG images are accepted. Videos and other files are not.'
  if (file.size > MAX_BYTES) return 'This file is larger than 20 MB. Please choose a smaller image.'
  const dims = await readDimensions(file)
  if (!dims) return 'This file could not be read as an image. Please choose another JPEG or PNG.'
  if (dims.width < MIN_SIDE || dims.height < MIN_SIDE)
    return `This image is ${dims.width} × ${dims.height} px. Images must be at least 512 × 512 px.`
  return ''
}

/** Today as YYYY-MM-DD in the user's own time zone (for date inputs). */
export function todayISO() {
  const d = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
