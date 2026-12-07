import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import AppLayout from './components/AppLayout'
import Dashboard from './pages/Dashboard'
import Signals from './pages/Signals'
import ErMai from './pages/ErMai'
import Strategies from './pages/Strategies'
import Positions from './pages/Positions'
import Runs from './pages/Runs'
import Reviews from './pages/Reviews'
import Agents from './pages/Agents'
import DeepAnalysis from './pages/DeepAnalysis'
import DeepRunDetail from './pages/DeepRunDetail'
import Reports from './pages/Reports'
import Schedules from './pages/Schedules'
import Providers from './pages/Providers'
import Tools from './pages/Tools'
import './styles.css'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider locale={zhCN}>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<AppLayout />}>
              <Route index element={<Dashboard />} />
              <Route path="signals" element={<Signals />} />
              <Route path="ermai" element={<ErMai />} />
              <Route path="strategies" element={<Strategies />} />
              <Route path="positions" element={<Positions />} />
              <Route path="agents" element={<Agents />} />
              <Route path="deep" element={<DeepAnalysis />} />
              <Route path="deep/:runId" element={<DeepRunDetail />} />
              <Route path="settings" element={<Navigate to="/settings/providers" replace />} />
              <Route path="settings/providers" element={<Providers />} />
              <Route path="settings/tools" element={<Tools />} />
              <Route path="settings/schedules" element={<Schedules />} />
              <Route path="schedules" element={<Navigate to="/settings/schedules" replace />} />
              <Route path="reports" element={<Reports />} />
              <Route path="runs" element={<Runs />} />
              <Route path="reviews" element={<Reviews />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </ConfigProvider>
  </StrictMode>,
)
