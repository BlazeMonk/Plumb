// React root (docs/06 §4 P3). Mounts the single-screen control board into index.html's #root.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { App } from './App'
import './styles.css'

const root = document.getElementById('root')
if (!root) throw new Error('index.html is missing the #root element.')

createRoot(root).render(
  <StrictMode>
    <App preview={new URLSearchParams(window.location.search).get('preview') === '1'} />
  </StrictMode>,
)
