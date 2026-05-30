import React, { useState } from 'react'

const MENU_ITEMS = [
  { id: 'file',  label: 'File' },
  { id: 'edit',  label: 'Edit' },
  { id: 'view',  label: 'View' },
  { id: 'ai',    label: 'AI' },
]

export default function TopToolbar({
  activeView,
  onViewChange,
  searchOpen,
  onSearchToggle,
  chatOpen,
  onChatToggle,
  onSettingsClick,
}) {
  const [activeMenu, setActiveMenu] = useState(null)

  const handleMenuClick = (id) => {
    setActiveMenu(activeMenu === id ? null : id)
    // For 'view' menu items that map to panels, also update the active view
    if (id === 'view' && onViewChange) {
      // View menu toggles panel visibility — handled by dropdown
    }
  }

  const handleViewSelect = (viewId) => {
    if (onViewChange) onViewChange(viewId)
    setActiveMenu(null)
  }

  return (
    <div className="top-toolbar">
      <div className="toolbar-left">
        <div className="toolbar-logo">
          <span className="logo-icon">◆</span>
          <span className="logo-text">Uta</span>
        </div>

        <div className="toolbar-menus">
          {MENU_ITEMS.map(item => (
            <div key={item.id} className="toolbar-menu-wrapper">
              <button
                className={`toolbar-menu-btn ${activeMenu === item.id ? 'active' : ''}`}
                onClick={() => handleMenuClick(item.id)}
              >
                {item.label}
              </button>

              {activeMenu === item.id && (
                <div className="toolbar-dropdown">
                  {item.id === 'file' && (
                    <>
                      <button className="dropdown-item">New File</button>
                      <button className="dropdown-item">Open File</button>
                      <button className="dropdown-item">Save</button>
                      <button className="dropdown-item">Save As...</button>
                      <div className="dropdown-separator" />
                      <button className="dropdown-item">Export</button>
                    </>
                  )}
                  {item.id === 'edit' && (
                    <>
                      <button className="dropdown-item">Undo</button>
                      <button className="dropdown-item">Redo</button>
                      <div className="dropdown-separator" />
                      <button className="dropdown-item">Cut</button>
                      <button className="dropdown-item">Copy</button>
                      <button className="dropdown-item">Paste</button>
                      <div className="dropdown-separator" />
                      <button className="dropdown-item">Find & Replace</button>
                    </>
                  )}
                  {item.id === 'view' && (
                    <>
                      <button
                        className={`dropdown-item ${activeView === 'files' ? 'active' : ''}`}
                        onClick={() => handleViewSelect('files')}
                      >
                        Explorer
                      </button>
                      <button
                        className={`dropdown-item ${activeView === 'search' ? 'active' : ''}`}
                        onClick={() => handleViewSelect('search')}
                      >
                        Search
                      </button>
                      <button
                        className={`dropdown-item ${activeView === 'git' ? 'active' : ''}`}
                        onClick={() => handleViewSelect('git')}
                      >
                        Source Control
                      </button>
                      <button
                        className={`dropdown-item ${activeView === 'memory' ? 'active' : ''}`}
                        onClick={() => handleViewSelect('memory')}
                      >
                        🧠 Memory
                      </button>
                      <button
                        className={`dropdown-item ${activeView === 'mcp' ? 'active' : ''}`}
                        onClick={() => handleViewSelect('mcp')}
                      >
                        🔌 MCP Servers
                      </button>
                      <div className="dropdown-separator" />
                      <button className="dropdown-item">Toggle Terminal</button>
                      <button className="dropdown-item">Toggle Sidebar</button>
                    </>
                  )}
                  {item.id === 'ai' && (
                    <>
                      <button className="dropdown-item">Chat</button>
                      <button className="dropdown-item">Autocomplete</button>
                      <button className="dropdown-item">Explain Code</button>
                      <button className="dropdown-item">Generate</button>
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="toolbar-right">
        <button
          className={`toolbar-icon-btn ${searchOpen ? 'active' : ''}`}
          onClick={onSearchToggle}
          title="Search"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.35-4.35" />
          </svg>
        </button>

        <button
          className={`toolbar-icon-btn ${chatOpen ? 'active' : ''}`}
          onClick={onChatToggle}
          title="Chat"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>
        </button>

        <button
          className="toolbar-icon-btn"
          onClick={onSettingsClick}
          title="Settings"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </svg>
        </button>
      </div>
    </div>
  )
}
