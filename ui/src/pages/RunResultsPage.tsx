import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Box, Tab, Tabs, Typography } from '@mui/material'

import { AppShell } from '../components/AppShell'

import { ResultsDashboard } from '../sections/ResultsDashboard'
import { FeatureRequestsAndJira } from '../sections/FeatureRequestsAndJira'

function a11yProps(index: number) {
  return {
    id: `run-results-tab-${index}`,
    'aria-controls': `run-results-tabpanel-${index}`,
  }
}

function TabPanel(props: { value: number; index: number; children: React.ReactNode }) {
  const { value, index, children } = props
  return (
    <div role="tabpanel" hidden={value !== index} id={`run-results-tabpanel-${index}`} aria-labelledby={`run-results-tab-${index}`}>
      {value === index && <Box sx={{ pt: 2 }}>{children}</Box>}
    </div>
  )
}

export function RunResultsPage() {
  const { runId } = useParams()
  const resolvedRunId = useMemo(() => Number(runId), [runId])
  const [tab, setTab] = useState(0)

  if (!Number.isFinite(resolvedRunId)) {
    return (
      <AppShell>
        <Typography variant="h6">Invalid run id.</Typography>
      </AppShell>
    )
  }

  return (
    <AppShell>
      <Typography variant="h4" sx={{ mb: 0.5 }}>
        Results
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Run ID: <b>{resolvedRunId}</b>
      </Typography>

      <Tabs value={tab} onChange={(_, v) => setTab(v)} aria-label="run results tabs">
        <Tab label="Overview" {...a11yProps(0)} />
        <Tab label="Features & Jira" {...a11yProps(1)} />
      </Tabs>

      <TabPanel value={tab} index={0}>
        <ResultsDashboard runId={resolvedRunId} />
      </TabPanel>
      <TabPanel value={tab} index={1}>
        <FeatureRequestsAndJira runId={resolvedRunId} />
      </TabPanel>
    </AppShell>
  )
}
