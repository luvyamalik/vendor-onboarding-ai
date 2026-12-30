import { Navigate, Route, Routes } from 'react-router-dom'
import { AdminRoute, VendorRoute } from './auth/ProtectedRoute'
import { AdminLayout } from './components/layout/AdminLayout'
import { VendorLayout } from './components/layout/VendorLayout'
import { AdminAuditPage } from './pages/admin/AdminAuditPage'
import { AdminDashboardPage } from './pages/admin/AdminDashboardPage'
import { AdminProfilePage } from './pages/admin/AdminProfilePage'
import { AdminQueuePage } from './pages/admin/AdminQueuePage'
import { AdminRevealPage } from './pages/admin/AdminRevealPage'
import { AdminSubmissionPage } from './pages/admin/AdminSubmissionPage'
import { AdminVendorsPage } from './pages/admin/AdminVendorsPage'
import { DemoEntryPage } from './pages/DemoEntryPage'
import { LoginPage } from './pages/LoginPage'
import { VendorHistoryPage } from './pages/VendorHistoryPage'
import { VendorResubmitPage } from './pages/VendorResubmitPage'
import { VendorStatusPage } from './pages/VendorStatusPage'
import { VendorSubmitPage } from './pages/VendorSubmitPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<DemoEntryPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route element={<VendorRoute />}>
        <Route element={<VendorLayout />}>
          <Route path="/vendor/submit" element={<VendorSubmitPage />} />
          <Route path="/vendor/status" element={<VendorStatusPage />} />
          <Route path="/vendor/resubmit" element={<VendorResubmitPage />} />
          <Route path="/vendor/history" element={<VendorHistoryPage />} />
        </Route>
      </Route>
      <Route element={<AdminRoute />}>
        <Route element={<AdminLayout />}>
          <Route path="/admin" element={<Navigate to="/admin/dashboard" replace />} />
          <Route path="/admin/dashboard" element={<AdminDashboardPage />} />
          <Route path="/admin/queue" element={<AdminQueuePage />} />
          <Route path="/admin/submissions/:id" element={<AdminSubmissionPage />} />
          <Route path="/admin/submissions/:id/reveal" element={<AdminRevealPage />} />
          <Route path="/admin/audit" element={<AdminAuditPage />} />
          <Route path="/admin/profile" element={<AdminProfilePage />} />
          <Route path="/admin/vendors" element={<AdminVendorsPage />} />
        </Route>
      </Route>
      <Route path="*" element={<p className="p-8">Page not found.</p>} />
    </Routes>
  )
}
