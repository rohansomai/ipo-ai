import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { initTheme } from './lib/store.js'
import './styles.css'
import './accounts.css'
import './pipeline.css'

initTheme()
createRoot(document.getElementById('root')).render(<React.StrictMode><App /></React.StrictMode>)
