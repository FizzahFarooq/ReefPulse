import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api, applyFieldErrors, errorMessage } from '../api/client'
import { rules } from '../auth/validation'
import AuthLayout from '../layouts/AuthLayout'
import { Alert, Button, TextField } from '../components/ui'

/** M3 – Password recovery: request a reset link (FR3.1). */
export default function ForgotPasswordPage() {
  const [sent, setSent] = useState('')
  const [formError, setFormError] = useState('')
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({ defaultValues: { email: '' } })

  const request = useMutation({
    mutationFn: (body) => api.post('/auth/forgot-password', body).then((r) => r.data.message),
  })

  const onSubmit = (values) => {
    setFormError('')
    request.mutate(values, {
      onSuccess: setSent,
      onError: (error) => {
        if (!applyFieldErrors(error, setError)) setFormError(errorMessage(error))
      },
    })
  }

  return (
    <AuthLayout
      title="Forgot your password?"
      subtitle="Enter the email you registered with and we will send you a reset link. It works once and expires after 60 minutes."
      footer={
        <Link to="/login" className="font-medium text-teal-700 hover:underline">
          Back to Log In
        </Link>
      }
    >
      {sent ? (
        <Alert kind="success">{sent}</Alert>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
          <Alert>{formError}</Alert>
          <TextField
            id="email"
            label="Email"
            type="email"
            autoComplete="email"
            error={errors.email?.message}
            {...register('email', rules.email)}
          />
          <Button type="submit" className="w-full" loading={request.isPending}>
            Send Reset Link
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
