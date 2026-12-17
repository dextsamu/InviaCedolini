import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@astryxdesign/core/reset.css'
import '@astryxdesign/core/astryx.css'
import { Theme } from '@astryxdesign/core/theme'
import { LayerProvider } from '@astryxdesign/core/Layer'
import { themes, defaultThemeSlug } from './astryx-themes'
import { InternationalizationProvider } from '@astryxdesign/core/i18n'
import itIT from '@astryxdesign/core/locales/it-IT.json'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <InternationalizationProvider locale="it-IT" messages={{ 'it-IT': itIT }}>
    <Theme theme={themes[defaultThemeSlug]} mode="system">
      <LayerProvider>
        <App />
      </LayerProvider>
    </Theme>
    </InternationalizationProvider>
  </StrictMode>,
)
