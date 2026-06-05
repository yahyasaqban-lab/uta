import React, { useRef, useEffect, useCallback } from 'react'
import { EditorView, keymap, placeholder } from '@codemirror/view'
import { EditorState, Compartment } from '@codemirror/state'
import { defaultKeymap, history, historyKeymap } from '@codemirror/commands'
import { markdown } from '@codemirror/lang-markdown'
import { languages } from '@codemirror/language-data'
import { oneDark } from '@codemirror/theme-one-dark'
import { syntaxHighlighting, defaultHighlightStyle } from '@codemirror/language'
import { indentOnInput, bracketMatching } from '@codemirror/language'

interface EditorProps {
  value: string
  onChange?: (value: string) => void
  onSave?: () => void
  readonly?: boolean
  placeholderText?: string
}

export default function Editor({ value, onChange, onSave, readonly = false, placeholderText = 'Start writing...' }: EditorProps) {
  const editorRef = useRef<HTMLDivElement>(null)
  const viewRef = useRef<EditorView | null>(null)
  const onChangeRef = useRef(onChange)
  const onSaveRef = useRef(onSave)

  // Keep callback refs current
  useEffect(() => { onChangeRef.current = onChange }, [onChange])
  useEffect(() => { onSaveRef.current = onSave }, [onSave])

  // Initialize editor once
  useEffect(() => {
    if (!editorRef.current) return

    const updateListener = EditorView.updateListener.of((update) => {
      if (update.docChanged) {
        const docStr = update.state.doc.toString()
        onChangeRef.current?.(docStr)
      }
    })

    const saveKeymap = keymap.of([
      {
        key: 'Mod-s',
        run: () => {
          onSaveRef.current?.()
          return true
        },
      },
      ...defaultKeymap,
    ])

    const state = EditorState.create({
      doc: value,
      extensions: [
        history(),
        keymap.of(historyKeymap),
        saveKeymap,
        markdown({ codeLanguages: languages }),
        syntaxHighlighting(defaultHighlightStyle, { fallback: true }),
        oneDark,
        bracketMatching(),
        indentOnInput(),
        placeholder(placeholderText),
        updateListener,
        EditorView.lineWrapping,
        EditorView.theme({
          '&': { height: '100%' },
          '.cm-scroller': { overflow: 'auto', fontFamily: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace", fontSize: '14px' },
          '.cm-content': { padding: '12px 8px' },
          '.cm-cursor': { borderLeftColor: '#e8c547' },
          '.cm-selectionBackground': { backgroundColor: '#3a2e5a !important' },
          '&.cm-focused .cm-selectionBackground': { backgroundColor: '#4a3e6a !important' },
          '.cm-activeLine': { backgroundColor: 'rgba(232, 197, 71, 0.05)' },
          '.cm-gutters': { backgroundColor: '#1a1423', borderRight: '1px solid #2a1f3a', color: '#6b5b7b' },
          '.cm-activeLineGutter': { backgroundColor: 'rgba(232, 197, 71, 0.08)' },
          '.cm-placeholder': { color: '#6b5b7b', fontStyle: 'italic' },
        }),
      ].filter(Boolean),
    })

    const view = new EditorView({
      state,
      parent: editorRef.current,
    })

    viewRef.current = view

    return () => {
      view.destroy()
      viewRef.current = null
    }
    // Only run on mount — content synced via compartment
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Sync external value into editor when it changes externally
  useEffect(() => {
    const view = viewRef.current
    if (!view) return
    const currentDoc = view.state.doc.toString()
    if (currentDoc !== value) {
      view.dispatch({
        changes: {
          from: 0,
          to: currentDoc.length,
          insert: value,
        },
      })
    }
  }, [value])

  return (
    <div className="editor-pane" ref={editorRef} />
  )
}
