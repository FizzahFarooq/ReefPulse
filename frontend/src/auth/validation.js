// Same rules as the API (backend/app/auth/schemas.py) so users see errors before submitting.

export const PASSWORD_RULE =
  'Password must be at least 8 characters and contain letters and numbers.'

export const rules = {
  fullName: {
    validate: (v) => v.trim().length > 0 || 'Full name is required.',
    maxLength: { value: 120, message: 'Full name must be at most 120 characters.' },
  },
  organization: {
    validate: (v) => v.trim().length > 0 || 'Organization is required.',
    maxLength: { value: 160, message: 'Organization must be at most 160 characters.' },
  },
  email: {
    required: 'Email is required.',
    pattern: {
      value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
      message: 'Enter a valid email address, e.g. name@example.com.',
    },
  },
  newPassword: {
    required: 'Password is required.',
    validate: (v) => (v.length >= 8 && /[A-Za-z]/.test(v) && /\d/.test(v)) || PASSWORD_RULE,
  },
  password: { required: 'Password is required.' },
}

export const confirmRule = (getValues) => ({
  required: 'Please confirm your password.',
  validate: (v) => v === getValues('password') || 'Passwords do not match.',
})
