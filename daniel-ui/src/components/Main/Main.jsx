import React, {useContext, useEffect, useRef, useState} from 'react';
import './Main.css';
import {assets} from "../../assets/assets.js";
import {Context} from "../../context/Context.jsx";

const Main = () => {
    const {onSent, recentPrompt, showResult, loading, streaming, resultData, setInput, input} = useContext(Context);
    const resultRef = useRef(null);
    const [rows, setRows] = useState(1);
    const [menuOpen, setMenuOpen] = useState(false);
    const [rightPanelOpen, setRightPanelOpen] = useState(false);
    const [runOpen, setRunOpen] = useState(false);
    const [reviewOpen, setReviewOpen] = useState(false);
    const [pluginPanelOpen, setPluginPanelOpen] = useState(false);

    useEffect(() => {
        const updateRows = () => {
            setRows(window.innerWidth <= 620 ? 2 : 1);
        };

        updateRows();
        window.addEventListener('resize', updateRows);
        return () => window.removeEventListener('resize', updateRows);
    }, []);

    useEffect(() => {
        if (resultRef.current) {
            resultRef.current.scrollTop = resultRef.current.scrollHeight;
        }
    }, [resultData]);

    const sendPrompt = () => {
        if (!input.trim()) {
            return;
        }
        onSent();
    };

    return (
        <main className={`main ${showResult ? 'conversation-mode' : 'home-mode'} ${rightPanelOpen ? 'with-right-panel' : ''}`}>
            <WorkspaceChrome
                menuOpen={menuOpen}
                setMenuOpen={setMenuOpen}
                runOpen={runOpen}
                setRunOpen={setRunOpen}
                reviewOpen={reviewOpen}
                setReviewOpen={setReviewOpen}
                rightPanelOpen={rightPanelOpen}
                setRightPanelOpen={setRightPanelOpen}
                pluginPanelOpen={pluginPanelOpen}
                setPluginPanelOpen={setPluginPanelOpen}
            />
            <RightControlPanel open={rightPanelOpen}/>
            <PluginPanel open={pluginPanelOpen}/>

            {!showResult ? (
                <section className="home-center" aria-label="Daniel assistant home">
                    <div className="center-glow" aria-hidden="true"></div>
                    <h1>Ask away, Innocent!</h1>
                    <ProcessingBadge active={loading} streaming={streaming}/>
                    <ThreadTabs/>
                    <Composer
                        input={input}
                        rows={rows}
                        setInput={setInput}
                        onSent={sendPrompt}
                        placeholder="Ask Daniel"
                    />
                </section>
            ) : (
                <section className="conversation">
                    <div className="result" ref={resultRef}>
                        <div className="user-bubble">
                            <p>{recentPrompt}</p>
                        </div>
                        <ProcessingBadge active={loading} streaming={streaming}/>
                        <div className="assistant-response">
                            {loading ?
                                <div className='loader'>
                                    <hr/>
                                    <hr/>
                                    <hr/>
                                </div>
                                :
                                <p dangerouslySetInnerHTML={{__html: resultData}}></p>
                            }
                            {!loading && <time className="reply-time">Sent just now</time>}
                        </div>
                    </div>
                    <div className="conversation-composer">
                        <Composer
                            input={input}
                            rows={rows}
                            setInput={setInput}
                            onSent={sendPrompt}
                            placeholder="Ask Daniel"
                        />
                        <p className="chat-disclaimer">Daniel can make mistakes.</p>
                    </div>
                </section>
            )}
        </main>
    );
}

const ProcessingBadge = ({active, streaming}) => {
    if (!active && !streaming) {
        return null;
    }

    return (
        <div className={`processing-badge ${active ? 'loading' : ''} ${streaming ? 'streaming' : ''}`} aria-live="polite">
            <span className="processing-dot"></span>
            <span>{active ? 'Daniel is thinking' : 'Daniel is typing'}</span>
        </div>
    );
};

const WorkspaceChrome = ({menuOpen, setMenuOpen, runOpen, setRunOpen, reviewOpen, setReviewOpen, rightPanelOpen, setRightPanelOpen, pluginPanelOpen, setPluginPanelOpen}) => {
    const menus = ["File", "Edit", "View", "Project", "Threads"];
    const runTargets = ["IDE", "File explorer", "Terminal"];
    const reviewTargets = ["Execution plan", "Diff review", "Pull request"];

    return (
        <header className="workspace-chrome" aria-label="Project controls">
            <div className="right-actions">
                <div className="project-menu-cluster">
                    <button className="chrome-icon-button" onClick={() => setMenuOpen(prev => !prev)} aria-label="Project menu">
                        <span>⌘</span>
                    </button>
                    <nav className={`project-menu ${menuOpen ? 'open' : ''}`} aria-label="Project menu items">
                        {menus.map((menu) => (
                            <button key={menu}>{menu}</button>
                        ))}
                    </nav>
                </div>
                <DropdownButton
                    label="Run"
                    open={runOpen}
                    setOpen={setRunOpen}
                    items={runTargets}
                />
                <DropdownButton
                    label="Review"
                    open={reviewOpen}
                    setOpen={setReviewOpen}
                    items={reviewTargets}
                />
                <button
                    className={`chrome-icon-button ${pluginPanelOpen ? 'active' : ''}`}
                    onClick={() => setPluginPanelOpen(prev => !prev)}
                    aria-label="Open plugins"
                >
                    <span>◇</span>
                </button>
                <button
                    className={`chrome-icon-button ${rightPanelOpen ? 'active' : ''}`}
                    onClick={() => setRightPanelOpen(prev => !prev)}
                    aria-label="Open right controls"
                >
                    <span>▣</span>
                </button>
            </div>
        </header>
    );
};

const PluginPanel = ({open}) => {
    const plugins = [
        {name: "Canva", detail: "Design assets and presentations", status: "Available"},
        {name: "Slack", detail: "Team messages and alerts", status: "Connect"},
        {name: "GitHub", detail: "Issues, PRs, and repositories", status: "Connected"},
        {name: "Notion", detail: "Docs and knowledge base", status: "Available"},
        {name: "Google Drive", detail: "Files and shared folders", status: "Connect"},
    ];

    return (
        <aside className={`plugin-panel ${open ? 'open' : ''}`} aria-label="Plugins">
            <div className="plugin-heading">
                <div>
                    <span>Plugins</span>
                    <strong>Connect tools</strong>
                </div>
                <button>Manage</button>
            </div>
            <label className="plugin-search">
                <span>Search</span>
                <input placeholder="Search Canva, Slack, GitHub..."/>
            </label>
            <div className="plugin-list">
                {plugins.map((plugin) => (
                    <button className="plugin-row" key={plugin.name}>
                        <span className="plugin-avatar">{plugin.name.slice(0, 1)}</span>
                        <span>
                            <strong>{plugin.name}</strong>
                            <small>{plugin.detail}</small>
                        </span>
                        <em>{plugin.status}</em>
                    </button>
                ))}
            </div>
        </aside>
    );
};

const DropdownButton = ({label, open, setOpen, items}) => {
    return (
        <div className="dropdown-control">
            <button className="chrome-button" onClick={() => setOpen(prev => !prev)}>
                {label}
                <span>⌄</span>
            </button>
            <div className={`dropdown-menu ${open ? 'open' : ''}`}>
                {items.map((item) => (
                    <button key={item}>{item}</button>
                ))}
            </div>
        </div>
    );
};

const ThreadTabs = () => {
    const tabs = [
        {name: "Refactor UI", state: "running"},
        {name: "Diffs", state: "ready"},
        {name: "Context 42%", state: "ready"},
    ];

    return (
        <div className="thread-tabs" aria-label="Project thread tabs">
            {tabs.map((tab) => (
                <button className="thread-tab" key={tab.name}>
                    <span className={`tab-state ${tab.state}`}></span>
                    {tab.name}
                </button>
            ))}
        </div>
    );
};

const RightControlPanel = ({open}) => {
    const controls = [
        {title: "CLI", detail: "Terminal ready"},
        {title: "Git", detail: "4 changed files"},
        {title: "Files", detail: "Explorer synced"},
        {title: "Browser", detail: "Local preview"},
        {title: "MCP", detail: "Tools connected"},
    ];

    return (
        <aside className={`right-control-panel ${open ? 'open' : ''}`} aria-label="Workspace controls">
            <div className="right-panel-heading">
                <span>Controls</span>
                <strong>Project</strong>
            </div>
            {controls.map((control) => (
                <button className="control-card" key={control.title}>
                    <strong>{control.title}</strong>
                    <span>{control.detail}</span>
                </button>
            ))}
        </aside>
    );
};

const Composer = ({input, rows, setInput, onSent, placeholder}) => {
    const [attachOpen, setAttachOpen] = useState(false);
    const [audioActive, setAudioActive] = useState(true);
    const attachmentItems = ["Attach file", "Attach photo", "Select plugin", "Add project context"];

    return (
        <div className="composer-wrap">
            <div className={`attachment-menu ${attachOpen ? 'open' : ''}`}>
                {attachmentItems.map((item) => (
                    <button key={item}>{item}</button>
                ))}
            </div>
            <div className="composer">
                <button className="composer-tool" aria-label="Add context" onClick={() => setAttachOpen(prev => !prev)}>
                    <span>+</span>
                </button>
                <textarea rows={rows}
                          onChange={(e) => setInput(e.target.value)}
                          onKeyDown={(e) => {
                              if (e.key === 'Enter' && !e.shiftKey) {
                                  e.preventDefault();
                                  onSent();
                              }
                          }}
                          value={input}
                          placeholder={placeholder}
                />
                <div className="composer-actions">
                    <button
                        className={`wave-button ${audioActive ? 'active' : ''}`}
                        onClick={() => setAudioActive(prev => !prev)}
                        aria-label={audioActive ? "Disable Daniel voice" : "Enable Daniel voice"}
                    >
                        <span></span>
                        <span></span>
                        <span></span>
                        <span></span>
                    </button>
                    <span className={`active-dot ${audioActive ? 'on' : ''}`} aria-label={audioActive ? "Mic armed" : "Mic off"}></span>
                    <button className="composer-tool" aria-label="Voice input">
                        <img src={assets.mic_icon} alt=""/>
                    </button>
                </div>
            </div>
        </div>
    );
};

export default Main;
