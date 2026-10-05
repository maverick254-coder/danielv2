import React, {useContext, useState} from 'react';
import './Sidebar.css';
import {assets} from '../../assets/assets';
import {Context} from '../../context/Context';

const Sidebar = () => {
    const [extended, setExtended] = useState(false);
    const {onSent, prevPrompts, setRecentPrompt, newChat} = useContext(Context);

    const loadPrompt = async (prompt) => {
        setRecentPrompt(prompt);
        await onSent(prompt);
    };

    const recentItems = prevPrompts.length ? prevPrompts.slice(-6).reverse() : [
        "Daniel UI cleanup",
        "Project controls pass",
        "Composer context menu",
        "Right panel controls",
    ];

    const primaryItems = [
        {label: "New chat", icon: assets.plus_icon, action: newChat, active: true},
        {label: "Search chats", icon: assets.compass_icon},
        {label: "Library", icon: assets.gallery_icon},
        {label: "Plugins", icon: assets.bulb_icon},
    ];

    return (
        <aside className={`sidebar ${extended ? 'extended' : 'collapsed'}`}>
            <div className="sidebar-top">
                <div className="brand-row">
                    <div className="brand-mark">D</div>
                    <strong className={extended ? '' : 'hide-label'}>Daniel</strong>
                </div>
                <button className="sidebar-toggle" onClick={() => setExtended(prev => !prev)} aria-label={extended ? "Close sidebar" : "Open sidebar"}>
                    <img src={assets.menu_icon} alt=""/>
                </button>
            </div>

            <nav className="tool-nav" aria-label="Daniel tools">
                {primaryItems.map((item) => (
                    <button
                        className={`tool-item ${item.active ? 'active' : ''}`}
                        key={item.label}
                        onClick={item.action}
                        title={extended ? undefined : item.label}
                    >
                        <img src={item.icon} alt=""/>
                        <span className={extended ? '' : 'hide-label'}>{item.label}</span>
                    </button>
                ))}
            </nav>

            <div className="project-section">
                <p className={extended ? 'section-title' : 'hide-label'}>Projects</p>
                <button className="tool-item project-button" title={extended ? undefined : "New project"}>
                    <span className="text-icon">+</span>
                    <span className={extended ? '' : 'hide-label'}>New project</span>
                </button>
                <button className="tool-item" title={extended ? undefined : "Open project"}>
                    <img src={assets.code_icon} alt=""/>
                    <span className={extended ? '' : 'hide-label'}>Open project</span>
                </button>
            </div>

            <div className="recent-section">
                <p className={extended ? 'section-title' : 'hide-label'}>Recents</p>
                <div className={extended ? 'recent-list' : 'hide-label'}>
                    {recentItems.map((item) => (
                        <button onClick={() => loadPrompt(item)} className="recent-link" key={item}>
                            {item}
                        </button>
                    ))}
                </div>
            </div>

            <div className="sidebar-bottom">
                <button className="settings-button" aria-label="Settings">
                    <img src={assets.setting_icon} alt=""/>
                    <span className={extended ? '' : 'hide-label'}>Settings</span>
                </button>
            </div>
        </aside>
    );
}

export default Sidebar;
