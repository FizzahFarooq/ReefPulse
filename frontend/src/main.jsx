import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router'
import './index.css'
import App from './App.jsx'
import { setSessionExpiredHandler } from './api/client'
import { ME_KEY } from './auth/useAuth'

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: true, retry: 1 } },
})

// A 401 from any protected call means the session timed out or was ended elsewhere:
// clear cached data and let the route guard send the user to the login page.
setSessionExpiredHandler(() => {
  sessionStorage.setItem('sessionExpired', '1')
  queryClient.clear()
  queryClient.setQueryData(ME_KEY, null)
})

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
