import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { api, applyFieldErrors, errorMessage } from '../api/client'
import { ME_KEY } from '../auth/useAuth'
import { PASSWORD_RULE, confirmRule, rules } from '../auth/validation'
import AuthLayout from '../layouts/AuthLayout'
import { Alert, Button, TextField } from '../components/ui'

const INVALID = 'This reset link is invalid, has expired or was already used. Request a new one.'

/** M3 – Password recovery: set a new password through the e-mailed link (FR3.2–FR3.6). */
export default function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [linkError, setLinkError] = useState('')
  const [formError, setFormError] = useState('')

  const check = useQuery({
    queryKey: ['reset-token', token],
    queryFn: () => api.post('/auth/reset-password/check', { token }).then(() => true),
    enabled: Boolean(token),
    retry: false,
  })

  const {
    register,
    handleSubmit,
    setError,
    resetField,
    getValues,
    formState: { errors },
  } = useForm({ defaultValues: { password: '', confirm_password: '' } })

  const reset = useMutation({
    mutationFn: (body) => api.post('/auth/reset-password', body).then((r) => r.data.message),
  })

  const onSubmit = (values) => {
    setFormError('')
    reset.mutate(
      { ...values, token },
      {
        onSuccess: (message) => {
          qc.setQueryData(ME_KEY, null) // every session of the account was ended (FR3.4)
          navigate('/login', { replace: true, state: { message } })
        },
        onError: (error) => {
          resetField('password')
          resetField('confirm_password')
          if (error.response?.data?.valid === false) setLinkError(error.response.data.message)
          else if (!applyFieldErrors(error, setError)) setFormError(errorMessage(error))
        },
      },
    )
  }

  const invalid = !token || check.isError || linkError
  const footer = (
    <Link to="/login" className="font-medium text-teal-300 hover:underline">
      Back to Log In
    </Link>
  )

  if (invalid) {
    const message =
      linkError ||
      (check.error?.response ? (check.error.response.data?.message ?? INVALID) : null) ||
      (token ? errorMessage(check.error) : INVALID)
    return (
      <AuthLayout title="Reset link not valid" footer={footer}>
        <div className="space-y-4">
          <Alert>{message}</Alert>
          <Link
            to="/forgot-password"
            className="block w-full rounded-lg bg-teal-400 px-4 py-2 text-center text-sm font-semibold text-slate-950 hover:bg-teal-300"
          >
            Request a new link
          </Link>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Choose a new password" subtitle={PASSWORD_RULE} footer={footer}>
      {check.isPending ? (
        <p className="text-sm text-slate-400">Checking your link…</p>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
          <Alert>{formError}</Alert>
          <TextField
            id="password"
            label="New password"
            type="password"
            autoComplete="new-password"
            error={errors.password?.message}
            {...register('password', rules.newPassword)}
          />
          <TextField
            id="confirm_password"
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            error={errors.confirm_password?.message}
            {...register('confirm_password', confirmRule(getValues))}
          />
          <Button type="submit" className="w-full" loading={reset.isPending}>
            Reset Password
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
