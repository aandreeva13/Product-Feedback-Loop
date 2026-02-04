import { RunProgressPanel } from './RunProgressPanel'

export function ProcessingPanel(props: { runId: number }) {
  return <RunProgressPanel runId={props.runId} />
}
