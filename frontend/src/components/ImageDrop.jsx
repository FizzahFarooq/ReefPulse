import { useEffect, useMemo } from 'react'
import { useDropzone } from 'react-dropzone'
import { ACCEPT, RULES_TEXT } from '../lib/imageFile'

/**
 * Drag-and-drop / browse slot for one image (FR5.2, FR5.3). The parent owns the file and its
 * error; `onFile` receives the chosen File (or null when the user removes it).
 */
export default function ImageDrop({ id, label, file, error, onFile, compact = false }) {
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file])
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: ACCEPT,
    multiple: false,
    // rejected files (wrong type) are passed on too, so the parent's check can explain why
    onDrop: (accepted, rejected) => onFile(accepted[0] ?? rejected[0]?.file ?? null),
  })

  const errorId = `${id}-error`
  return (
    <div className="space-y-2">
      <span id={`${id}-label`} className="block text-sm font-medium text-slate-200">
        {label}
      </span>
      <div
        {...getRootProps({
          'aria-labelledby': `${id}-label`,
          'aria-describedby': error ? errorId : `${id}-rules`,
        })}
        className={`relative flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-xl border-2 border-dashed text-center transition ${
          compact ? 'h-44' : 'h-56'
        } ${
          error
            ? 'border-red-500 bg-red-500/5'
            : isDragActive
              ? 'border-teal-400 bg-teal-400/10'
              : 'border-slate-700 bg-slate-950 hover:border-teal-400/60'
        }`}
      >
        <input {...getInputProps({ id, 'data-testid': id })} />
        {preview ? (
          <>
            <img
              src={preview}
              alt=""
              className="absolute inset-0 h-full w-full object-cover opacity-60"
            />
            <div className="relative rounded-lg bg-slate-950/80 px-3 py-2 text-sm">
              <p className="max-w-56 truncate font-medium text-slate-100">{file.name}</p>
              <p className="text-xs text-slate-300">
                {(file.size / 1024 / 1024).toFixed(1)} MB · click or drop to replace
              </p>
            </div>
          </>
        ) : (
          <div className="px-4">
            <p className="text-sm font-medium text-slate-200">
              {isDragActive ? 'Drop the image here' : 'Drag & drop an image, or click to browse'}
            </p>
            <p id={`${id}-rules`} className="mt-1 text-xs text-slate-400">
              {RULES_TEXT}
            </p>
          </div>
        )}
      </div>
      {file && (
        <button
          type="button"
          onClick={() => onFile(null)}
          className="text-xs font-medium text-slate-300 hover:text-white hover:underline"
        >
          Remove image
        </button>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-sm text-red-400">
          {error}
        </p>
      )}
    </div>
  )
}
