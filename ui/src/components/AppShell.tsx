import type { PropsWithChildren } from 'react'

import { AppBar, Box, Container, Toolbar, Typography } from '@mui/material'

export function AppShell(props: PropsWithChildren) {
  const { children } = props

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <AppBar position="sticky" elevation={0} color="transparent" sx={{ borderBottom: '1px solid', borderColor: 'divider', backdropFilter: 'blur(8px)' }}>
        <Toolbar>
          <Container maxWidth="lg" sx={{ px: { xs: 0, sm: 2 } }}>
            <Typography variant="h6" fontWeight={800}>
              Product Feedback Loop
            </Typography>
          </Container>
        </Toolbar>
      </AppBar>

      <Container maxWidth="lg" sx={{ py: { xs: 3, sm: 4 } }}>
        {children}
      </Container>
    </Box>
  )
}
