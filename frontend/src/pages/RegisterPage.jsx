import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useMutation } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { api, applyFieldErrors, errorMessage } from '../api/client'
import { PASSWORD_RULE, confirmRule, rules } from '../auth/validation'
import AuthLayout from '../layouts/AuthLayout'
import { Alert, Button, TextField } from '../components/ui'

/** M1 – Registration page (FR1.1–FR1.4). */
export default function RegisterPage() {
  const navigate = useNavigate()
  const [formError, setFormError] = useState('')
  const {
    register,
    handleSubmit,
    setError,
    resetField,
    getValues,
    formState: { errors },
  } = useForm({
    defaultValues: {
      full_name: '',
      email: '',
      organization: '',
      password: '',
      confirm_password: '',
    },
  })

  const signup = useMutation({ mutationFn: (body) => api.post('/auth/register', body) })

  const onSubmit = (values) => {
    setFormError('')
    signup.mutate(values, {
      onSuccess: () =>
        navigate('/login', { state: { message: 'Account created. You can now log in.' } }),
      onError: (error) => {
        resetField('password') // other fields are kept (USE-6)
        resetField('confirm_password')
        if (!applyFieldErrors(error, setError)) setFormError(errorMessage(error))
      },
    })
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="All fields are required."
      footer={
        <>
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-teal-700 hover:underline">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <Alert>{formError}</Alert>
        <TextField
          id="full_name"
          label="Full name"
          autoComplete="name"
          error={errors.full_name?.message}
          {...register('full_name', rules.fullName)}
        />
        <TextField
          id="email"
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register('email', rules.email)}
        />
        <TextField
          id="organization"
          label="Organization"
          autoComplete="organization"
          error={errors.organization?.message}
          {...register('organization', rules.organization)}
        />
        <TextField
          id="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          hint={PASSWORD_RULE}
          error={errors.password?.message}
          {...register('password', rules.newPassword)}
        />
        <TextField
          id="confirm_password"
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          error={errors.confirm_password?.message}
          {...register('confirm_password', confirmRule(getValues))}
        />
        <Button type="submit" className="w-full" loading={signup.isPending}>
          Register
        </Button>
      </form>
    </AuthLayout>
  )
}
