// A reactive job for component tests (the app's shared job is a `$state` too), so a test can
// feed job events and see the screen update.
import { newSyncView } from './sync'

export const testJob = $state(newSyncView())
