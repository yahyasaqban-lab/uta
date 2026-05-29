import React from 'react'

function FileIcon({ name, icons }) {
  const ext = name.split('.').pop()
  const icon = icons[ext]
  return <span className="file-icon">{icon || '📄'}</span>
}

function FileTreeItem({ item, depth, onSelect, currentFile, icons }) {
  const indent = `indent-${depth}`
  if (item.type === 'dir') {
    return (
      <>
        <div className={`file-item dir ${indent}`}>
          <span>📁</span>
          <span>{item.name}</span>
        </div>
        {item.children?.map((child, i) => (
          <FileTreeItem
            key={child.path || i}
            item={child}
            depth={depth + 1}
            onSelect={onSelect}
            currentFile={currentFile}
            icons={icons}
          />
        ))}
      </>
    )
  }
  return (
    <div
      className={`file-item ${indent} ${currentFile === item.path ? 'active' : ''}`}
      onClick={() => onSelect(item.path)}
    >
      <FileIcon name={item.name} icons={icons} />
      <span>{item.name}</span>
    </div>
  )
}

export default function FileTree({ files, onSelect, currentFile, icons }) {
  return files.map((item, i) => (
    <FileTreeItem
      key={item.path || i}
      item={item}
      depth={0}
      onSelect={onSelect}
      currentFile={currentFile}
      icons={icons}
    />
  ))
}
