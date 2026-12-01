import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api, applyFieldErrors, errorMessage } from '../api/client'
import { ME_KEY, useMe } from '../auth/useAuth'
import { rules } from '../auth/validation'
import { Alert, Button, TextField } from '../components/ui'

/** M4 – Profile and account settings (FR4.1–FR4.3). */
export default function ProfilePage() {
  const { data: user } = useMe()
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold text-slate-100">Profile &amp; settings</h1>
      <ProfileForm key={user.id} user={user} />
      <DeleteAccount />
    </div>
  )
}

function Card({ title, children, tone = 'default' }) {
  const border = tone === 'danger' ? 'border-red-500/40' : 'border-slate-800'
  return (
    <section className={`rounded-2xl border ${border} bg-slate-900 p-6 shadow-sm`}>
      <h2
        className={`text-lg font-semibold ${tone === 'danger' ? 'text-red-400' : 'text-slate-100'}`}
      >
        {title}
      </h2>
      <div className="mt-4">{children}</div>
    </section>
  )
}

function ProfileForm({ user }) {
  const qc = useQueryClient()
  const [saved, setSaved] = useState('')
  const [formError, setFormError] = useState('')
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isDirty },
  } = useForm({ defaultValues: { full_name: user.full_name, organization: user.organization } })

  const save = useMutation({
    mutationFn: (body) => api.patch('/profile', body).then((r) => r.data),
  })

  const onSubmit = (values) => {
    setSaved('')
    setFormError('')
    save.mutate(values, {
      onSuccess: (data) => {
        qc.setQueryData(ME_KEY, data.user)
        reset({ full_name: data.user.full_name, organization: data.user.organization })
        setSaved(data.message)
      },
      onError: (error) => {
        if (!applyFieldErrors(error, setError)) setFormError(errorMessage(error))
      },
    })
  }

  return (
    <Card title="Your details">
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <Alert kind="success">{saved}</Alert>
        <Alert>{formError}</Alert>
        <TextField
          id="full_name"
          label="Full name"
          error={errors.full_name?.message}
          {...register('full_name', rules.fullName)}
        />
        <TextField
          id="email"
          label="Email"
          value={user.email}
          disabled
          readOnly
          hint="Your email is your login and cannot be changed."
        />
        <TextField
          id="organization"
          label="Organization"
          error={errors.organization?.message}
          {...register('organization', rules.organization)}
        />
        <div className="flex justify-end">
          <Button type="submit" loading={save.isPending} disabled={!isDirty}>
            Save Changes
          </Button>
        </div>
      </form>
    </Card>
  )
}

function DeleteAccount() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [formError, setFormError] = useState('')
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({ defaultValues: { password: '' } })

  const remove = useMutation({ mutationFn: (body) => api.delete('/profile', { data: body }) })

  const close = () => {
    setOpen(false)
    setFormError('')
    reset()
  }

  const onSubmit = (values) => {
    setFormError('')
    remove.mutate(values, {
      onSuccess: () => {
        qc.clear()
        qc.setQueryData(ME_KEY, null)
        navigate('/login', {
          replace: true,
          state: { message: 'Your account and all its data have been deleted.' },
        })
      },
      onError: (error) => {
        reset({ password: '' })
        if (!applyFieldErrors(error, setError)) setFormError(errorMessage(error))
      },
    })
  }

  return (
    <Card title="Delete account" tone="danger">
      <p className="text-sm text-slate-300">
        Permanently deletes your account together with all uploaded images, analysis results, ARHS
        history and reports. Shared report links stop working. This cannot be undone.
      </p>
      <div className="mt-4 flex justify-end">
        <Button variant="danger" onClick={() => setOpen(true)}>
          Delete Account
        </Button>
      </div>

      {open && (
        <div
          className="fixed inset-0 z-20 flex items-center justify-center bg-black/70 px-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-title"
        >
          <form
            onSubmit={handleSubmit(onSubmit)}
            noValidate
            className="w-full max-w-md space-y-4 rounded-2xl bg-slate-900 p-6 shadow-xl"
          >
            <h3 id="delete-title" className="text-lg font-semibold text-slate-100">
              Delete your account?
            </h3>
            <p className="text-sm text-slate-300">
              All your data will be removed permanently. Enter your password to confirm.
            </p>
            <Alert>{formError}</Alert>
            <TextField
              id="delete_password"
              label="Password"
              type="password"
              autoComplete="current-password"
              autoFocus
              error={errors.password?.message}
              {...register('password', rules.password)}
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={close}>
                Cancel
              </Button>
              <Button type="submit" variant="danger" loading={remove.isPending}>
                Delete Account
              </Button>
            </div>
          </form>
        </div>
      )}
    </Card>
  )
}
