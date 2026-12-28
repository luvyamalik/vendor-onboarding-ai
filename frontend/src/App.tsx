import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './auth/ProtectedRoute'
import { VendorLayout } from './components/layout/VendorLayout'
import { LoginPage } from './pages/LoginPage'
import { VendorHistoryPage } from './pages/VendorHistoryPage'
import { VendorResubmitPage } from './pages/VendorResubmitPage'
import { VendorStatusPage } from './pages/VendorStatusPage'
import { VendorSubmitPage } from './pages/VendorSubmitPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<VendorLayout />}>
          <Route path="/vendor/submit" element={<VendorSubmitPage />} />
          <Route path="/vendor/status" element={<VendorStatusPage />} />
          <Route path="/vendor/resubmit" element={<VendorResubmitPage />} />
          <Route path="/vendor/history" element={<VendorHistoryPage />} />
        </Route>
      </Route>
      <Route path="*" element={<p className="p-8">Page not found.</p>} />
    </Routes>
  )
}
