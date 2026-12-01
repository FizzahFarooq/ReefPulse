import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// jsdom has no object URLs (used for image previews)
URL.createObjectURL ??= vi.fn(() => 'blob:preview')
URL.revokeObjectURL ??= vi.fn()

// vitest globals are off, so Testing Library cannot register its automatic cleanup
afterEach(() => {
  cleanup()
  sessionStorage.clear()
})
