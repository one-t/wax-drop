import { mount } from 'svelte'
import './app.css'
import App from './App.svelte'

// The CI smoke run drives first-run setup through this (dev builds only, not in releases).
if (import.meta.env.DEV) import('./smoke')

const app = mount(App, {
  target: document.getElementById('app')!,
})

export default app
