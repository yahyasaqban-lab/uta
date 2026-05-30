import React, { useState, useEffect } from 'react'
import { fetchFileTree, getIcon } from '../utils.js'

function FileTreeItem({ item, depth, onSelect, onToggle, expanded, currentFile }) {
  const indent = `indent-${Math.min(depth, 3)}`
  const isDir = item.type === 'dir'
  const isExpanded = expanded[item.path]

  if (isDir) {
    return (
      <>
        <div
          className={`file-item dir ${indent}`}
          onClick={() => onToggle(item.path)}
          style={{ cursor: 'pointer' }}
        >
          <span className="file-chevron" style={{
            display: 'inline-block',
            width: 14,
            textAlign: 'center',
            fontSize: 10,
            color: 'var(--text-muted)',
            transition: 'transform 0.15s',
            transform: isExpanded ? 'rotate(90deg)' : 'rotate(0deg)',
          }}>
            ▶
          </span>
          <span className="file-icon">📁</span>
          <span>{item.name}</span>
        </div>
        <div className={`tree-children ${isExpanded ? 'expanded' : ''}`}>
          {isExpanded && item.children?.map((child, i) => (
            <FileTreeItem
              key={child.path || i}
              item={child}
              depth={depth + 1}
              onSelect={onSelect}
              onToggle={onToggle}
              expanded={expanded}
              currentFile={currentFile}
            />
          ))}
        </div>
      </>
    )
  }

  return (
    <div
      className={`file-item ${indent} ${currentFile === item.path ? 'active' : ''}`}
      onClick={() => onSelect(item.path)}
    >
      <span style={{ width: 14 }} />
      <span className="file-icon">{getIcon(item.name)}</span>
      <span>{item.name}</span>
    </div>
  )
}

export default function FileTree({ files, onSelect, currentFile }) {
  const [expanded, setExpanded] = useState({})

  const handleToggle = (path) => {
    setExpanded(prev => ({ ...prev, [path]: !prev[path] }))
  }

  // Auto-expand first level
  useEffect(() => {
    const initial = {}
    files.forEach(f => {
      if (f.type === 'dir') initial[f.path] = true
    })
    setExpanded(initial)
  }, [files])

  return (
    <div className="file-tree">
      {files.map((item, i) => (
        <FileTreeItem
          key={item.path || i}
          item={item}
          depth={0}
          onSelect={onSelect}
          onToggle={handleToggle}
          expanded={expanded}
          currentFile={currentFile}
        />
      ))}
    </div>
  )
}
