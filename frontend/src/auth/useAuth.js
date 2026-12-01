import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'

export const ME_KEY = ['auth', 'me']

/** The logged-in user, or null. Re-checked when the tab regains focus (idle timeout). */
export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: async () => {
      try {
        const { data } = await api.get('/auth/me')
        return data.user
      } catch (error) {
        if (error.response?.status === 401) return null
        throw error
      }
    },
    staleTime: 60_000,
    retry: false,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body) => api.post('/auth/login', body).then((r) => r.data.user),
    onSuccess: (user) => qc.setQueryData(ME_KEY, user),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post('/auth/logout'),
    onSettled: () => {
      qc.clear() // drop every cached private answer
      qc.setQueryData(ME_KEY, null)
    },
  })
}
