import React, { useState } from 'react'
import { invoke } from '@tauri-apps/api/core'

interface AIProvider {
  name: string
  base_url: string
  api_key: string
  model: string
}

interface AIConfigDialogProps {
  providers: string[]
  providerModels: Record<string, string>
  onClose: () => void
  onProvidersChange: () => void
}

export default function AIConfigDialog({ providers, providerModels, onClose, onProvidersChange }: AIConfigDialogProps) {
  const [showAddForm, setShowAddForm] = useState(false)
  const [newProvider, setNewProvider] = useState<AIProvider>({
    name: '',
    base_url: '',
    api_key: '',
    model: '',
  })

  const handleAdd = async () => {
    if (!newProvider.name || !newProvider.base_url) return
    try {
      await invoke('add_provider', { provider: newProvider })
      setShowAddForm(false)
      setNewProvider({ name: '', base_url: '', api_key: '', model: '' })
      onProvidersChange()
    } catch (err) {
      console.error('Failed to add provider:', err)
    }
  }

  const handleRemove = async (name: string) => {
    try {
      await invoke('remove_provider', { name })
      onProvidersChange()
    } catch (err) {
      console.error('Failed to remove provider:', err)
    }
  }

  return (
    <div className="config-overlay" onClick={onClose}>
      <div className="config-dialog" onClick={e => e.stopPropagation()}>
        <div className="config-header">
          <span className="config-title">⚙️ AI Provider Settings</span>
          <button className="config-close-btn" onClick={onClose}>✕</button>
        </div>

        <div className="config-body">
          {providers.length === 0 && !showAddForm && (
            <div className="config-empty">
              No AI providers configured. Add one to start using AI features.
            </div>
          )}

          {providers.map(name => (
            <div key={name} className="config-provider-item">
              <div className="config-provider-info">
                <span className="config-provider-name">{name}</span>
                <span className="config-provider-model">{providerModels[name] || 'unknown'}</span>
              </div>
              <button className="config-provider-remove" onClick={() => handleRemove(name)} title="Remove provider">🗑️</button>
            </div>
          ))}

          {showAddForm && (
            <div className="config-add-form">
              <input className="config-input" placeholder="Provider name" value={newProvider.name} onChange={e => setNewProvider(p => ({ ...p, name: e.target.value }))} />
              <input className="config-input" placeholder="Base URL (e.g., https://api.openai.com/v1)" value={newProvider.base_url} onChange={e => setNewProvider(p => ({ ...p, base_url: e.target.value }))} />
              <input className="config-input" type="password" placeholder="API Key" value={newProvider.api_key} onChange={e => setNewProvider(p => ({ ...p, api_key: e.target.value }))} />
              <input className="config-input" placeholder="Model (e.g., gpt-4)" value={newProvider.model} onChange={e => setNewProvider(p => ({ ...p, model: e.target.value }))} />
              <div className="config-form-actions">
                <button className="config-btn config-btn-primary" onClick={handleAdd}>Add Provider</button>
                <button className="config-btn" onClick={() => setShowAddForm(false)}>Cancel</button>
              </div>
            </div>
          )}
        </div>

        <div className="config-footer">
          {!showAddForm && (
            <button className="config-btn config-btn-primary" onClick={() => setShowAddForm(true)}>
              + Add Provider
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
