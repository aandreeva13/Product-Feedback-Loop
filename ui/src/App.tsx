import { Navigate, Route, Routes } from 'react-router-dom'

import { HomePage } from './pages/HomePage'
import { RunProcessingPage } from './pages/RunProcessingPage'
import { RunReportPage } from './pages/RunReportPage'
import { RunResultsPage } from './pages/RunResultsPage'
import { ThemeDetailsPage } from './pages/ThemeDetailsPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/runs/:runId/processing" element={<RunProcessingPage />} />
      <Route path="/runs/:runId/results" element={<RunResultsPage />} />
      <Route path="/runs/:runId/report" element={<RunReportPage />} />
      <Route path="/runs/:runId/theme/:theme" element={<ThemeDetailsPage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
