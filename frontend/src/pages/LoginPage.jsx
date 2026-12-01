import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router'
import { applyFieldErrors, errorMessage } from '../api/client'
import { useLogin } from '../auth/useAuth'
import { rules } from '../auth/validation'
import AuthLayout from '../layouts/AuthLayout'
import { Alert, Button, TextField } from '../components/ui'

/** M2 – Login page (FR2.1–FR2.5). */
export default function LoginPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const login = useLogin()
  const [formError, setFormError] = useState('')
  const [expired] = useState(() => {
    const flag = sessionStorage.getItem('sessionExpired')
    sessionStorage.removeItem('sessionExpired')
    return Boolean(flag)
  })
  const {
    register,
    handleSubmit,
    setError,
    resetField,
    formState: { errors },
  } = useForm({ defaultValues: { email: '', password: '' } })

  const onSubmit = (values) => {
    setFormError('')
    login.mutate(values, {
      onSuccess: () => navigate(location.state?.from ?? '/dashboard', { replace: true }),
      onError: (error) => {
        resetField('password') // keep the e-mail, never keep a password (USE-6)
        if (!applyFieldErrors(error, setError)) setFormError(errorMessage(error))
      },
    })
  }

  const notice = location.state?.message

  return (
    <AuthLayout
      title="Log in"
      subtitle="Welcome back to ReefPulse."
      footer={
        <>
          New to ReefPulse?{' '}
          <Link to="/register" className="font-medium text-teal-700 hover:underline">
            Create account
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        {notice && <Alert kind="success">{notice}</Alert>}
        {expired && !notice && (
          <Alert kind="info">
            Your session ended after 30 minutes of inactivity. Please log in again.
          </Alert>
        )}
        <Alert>{formError}</Alert>
        <TextField
          id="email"
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register('email', rules.email)}
        />
        <TextField
          id="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register('password', rules.password)}
        />
        <div className="flex justify-end">
          <Link to="/forgot-password" className="text-sm font-medium text-teal-700 hover:underline">
            Forgot Password?
          </Link>
        </div>
        <Button type="submit" className="w-full" loading={login.isPending}>
          Log In
        </Button>
      </form>
    </AuthLayout>
  )
}
