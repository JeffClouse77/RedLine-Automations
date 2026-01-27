"""Flask web chat UI for the Workstation Automation Assistant."""

from __future__ import annotations

import os
import platform
import threading
import traceback
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template_string, request, jsonify

from assistant_bot.core.config import load_config
from assistant_bot.core.policy import PolicyEngine, RiskLevel
from assistant_bot.core.planner import Planner
from assistant_bot.core.ledger import Ledger
from assistant_bot.core.nlp import parse_intent, rewrite_for_planner
from assistant_bot.core.memory import ConversationMemory
from assistant_bot.skills.file_skill import FileSkill
from assistant_bot.skills.shell_skill import ShellSkill
from assistant_bot.skills.search_skill import SearchSkill
from assistant_bot.skills.browser_skill import BrowserSkill
from assistant_bot.skills.app_window_skill import AppWindowSkill
from assistant_bot.skills.workflow_skill import WorkflowSkill
from assistant_bot.skills.scheduler_skill import SchedulerSkill

HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Workstation Assistant</title>
<style>
  :root {
    --bg: #0f1117;
    --surface: #1a1d27;
    --surface2: #242736;
    --surface3: #2a2d3e;
    --border: #2e3142;
    --border-light: #3d4158;
    --text: #e4e4e7;
    --text-muted: #8b8fa3;
    --text-dim: #5c6078;
    --accent: #6366f1;
    --accent-hover: #818cf8;
    --accent-dim: rgba(99,102,241,0.15);
    --green: #22c55e;
    --green-dim: rgba(34,197,94,0.15);
    --yellow: #eab308;
    --yellow-dim: rgba(234,179,8,0.15);
    --red: #ef4444;
    --red-dim: rgba(239,68,68,0.15);
    --blue: #3b82f6;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
    background: var(--bg);
    color: var(--text);
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  /* Header */
  .header {
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-shrink: 0;
    z-index: 10;
  }
  .header-left { display: flex; align-items: center; gap: 12px; }
  .header h1 {
    font-size: 16px;
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .status-dot {
    width: 8px; height: 8px; border-radius: 50%;
    display: inline-block;
    transition: background 0.3s;
  }
  .status-dot.online { background: var(--green); box-shadow: 0 0 6px var(--green); }
  .status-dot.busy { background: var(--yellow); box-shadow: 0 0 6px var(--yellow); }
  .status-dot.error { background: var(--red); box-shadow: 0 0 6px var(--red); }
  .status-text { font-size: 11px; color: var(--text-muted); }
  .header-controls { display: flex; gap: 6px; }
  .hdr-btn {
    background: var(--surface2);
    border: 1px solid var(--border);
    color: var(--text-muted);
    padding: 5px 12px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 12px;
    transition: all 0.15s;
    white-space: nowrap;
  }
  .hdr-btn:hover { color: var(--text); border-color: var(--accent); }
  .hdr-btn.active { background: var(--accent); color: white; border-color: var(--accent); }
  .hdr-btn.danger:hover { border-color: var(--red); color: var(--red); }

  /* Main layout */
  .main-layout { flex: 1; display: flex; overflow: hidden; }

  /* Sidebar */
  .sidebar {
    width: 240px;
    background: var(--surface);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    flex-shrink: 0;
    overflow-y: auto;
  }
  .sidebar-section {
    padding: 14px 16px;
    border-bottom: 1px solid var(--border);
  }
  .sidebar-section h3 {
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: var(--text-dim);
    margin-bottom: 10px;
  }
  .quick-btn {
    display: block;
    width: 100%;
    text-align: left;
    background: var(--surface2);
    border: 1px solid var(--border);
    color: var(--text-muted);
    padding: 8px 12px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 12px;
    margin-bottom: 6px;
    transition: all 0.15s;
  }
  .quick-btn:hover { color: var(--text); border-color: var(--accent); background: var(--accent-dim); }
  .sys-info-item {
    font-size: 11px;
    color: var(--text-muted);
    padding: 3px 0;
    display: flex;
    justify-content: space-between;
  }
  .sys-info-item .val { color: var(--text); font-weight: 500; }

  /* Chat area */
  .chat-column { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
  .chat-container {
    flex: 1;
    overflow-y: auto;
    padding: 20px 24px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .message { max-width: 80%; animation: fadeIn 0.25s ease; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }
  .message.user { align-self: flex-end; }
  .message.assistant { align-self: flex-start; max-width: 90%; }
  .message .bubble {
    padding: 10px 14px;
    border-radius: 12px;
    font-size: 13.5px;
    line-height: 1.6;
    white-space: pre-wrap;
    word-wrap: break-word;
  }
  .message.user .bubble {
    background: var(--accent);
    color: white;
    border-bottom-right-radius: 4px;
  }
  .message.assistant .bubble {
    background: var(--surface);
    border: 1px solid var(--border);
    border-bottom-left-radius: 4px;
  }
  .message .meta {
    font-size: 10px;
    color: var(--text-dim);
    margin-top: 3px;
    padding: 0 4px;
  }
  .message.user .meta { text-align: right; }

  /* Plan card */
  .plan-card {
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
    margin: 6px 0;
  }
  .plan-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 12px;
  }
  .plan-header h3 {
    font-size: 12px;
    color: var(--accent);
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }
  .plan-header .step-count {
    font-size: 11px;
    color: var(--text-dim);
    background: var(--surface3);
    padding: 2px 8px;
    border-radius: 10px;
  }
  .plan-step {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border-radius: 6px;
    margin: 4px 0;
    font-size: 13px;
    background: var(--surface3);
    transition: background 0.15s;
  }
  .plan-step:hover { background: var(--border); }
  .plan-step .step-num {
    width: 22px; height: 22px;
    border-radius: 50%;
    background: var(--surface);
    color: var(--text-muted);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 11px;
    font-weight: 600;
    flex-shrink: 0;
  }
  .plan-step .step-text { flex: 1; }
  .plan-step .step-caps {
    font-size: 10px;
    color: var(--text-dim);
    display: block;
  }
  .risk-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 4px;
    flex-shrink: 0;
    letter-spacing: 0.3px;
  }
  .risk-LOW { background: var(--green-dim); color: var(--green); }
  .risk-MED { background: var(--yellow-dim); color: var(--yellow); }
  .risk-HIGH { background: var(--red-dim); color: var(--red); }
  .step-action-btn {
    padding: 3px 10px;
    border-radius: 4px;
    border: 1px solid var(--border);
    background: transparent;
    cursor: pointer;
    font-size: 11px;
    transition: all 0.15s;
    flex-shrink: 0;
  }
  .step-approve { color: var(--green); border-color: var(--green); }
  .step-approve:hover { background: var(--green); color: white; }
  .step-deny { color: var(--red); border-color: var(--red); }
  .step-deny:hover { background: var(--red); color: white; }
  .step-approved .step-num { background: var(--green); color: white; }
  .step-approved { opacity: 0.7; }
  .step-denied .step-num { background: var(--red); color: white; }
  .step-denied { opacity: 0.4; text-decoration: line-through; }

  .approval-bar {
    display: flex;
    gap: 8px;
    margin-top: 14px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }
  .approval-bar button {
    padding: 7px 18px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    cursor: pointer;
    font-size: 12px;
    font-weight: 500;
    transition: all 0.15s;
  }
  .btn-approve { border-color: var(--green); color: var(--green); }
  .btn-approve:hover { background: var(--green); color: white; }
  .btn-deny { border-color: var(--red); color: var(--red); }
  .btn-deny:hover { background: var(--red); color: white; }

  .result-block {
    background: var(--surface2);
    border-left: 3px solid var(--green);
    padding: 10px 14px;
    border-radius: 4px;
    margin: 6px 0;
    font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
    font-size: 12px;
    max-height: 250px;
    overflow-y: auto;
    line-height: 1.5;
  }
  .result-block.error { border-left-color: var(--red); }
  .result-block.blocked { border-left-color: var(--yellow); }
  .result-header {
    font-size: 11px;
    font-weight: 600;
    color: var(--text-muted);
    margin-bottom: 4px;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }

  /* Input */
  .input-area {
    background: var(--surface);
    border-top: 1px solid var(--border);
    padding: 14px 20px;
    flex-shrink: 0;
  }
  .input-row { display: flex; gap: 8px; }
  .input-row input {
    flex: 1;
    background: var(--surface2);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 11px 16px;
    border-radius: 8px;
    font-size: 13.5px;
    outline: none;
    transition: border-color 0.15s;
  }
  .input-row input:focus { border-color: var(--accent); }
  .input-row input::placeholder { color: var(--text-dim); }
  .send-btn {
    background: var(--accent);
    color: white;
    border: none;
    padding: 11px 22px;
    border-radius: 8px;
    font-size: 13px;
    cursor: pointer;
    font-weight: 500;
    transition: all 0.15s;
  }
  .send-btn:hover { background: var(--accent-hover); }
  .send-btn:disabled { opacity: 0.4; cursor: not-allowed; }
  .input-footer {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 6px;
  }
  .typing-indicator { color: var(--text-dim); font-size: 11px; height: 16px; }
  .input-hints { font-size: 10px; color: var(--text-dim); }
  .input-hints kbd {
    background: var(--surface2);
    border: 1px solid var(--border);
    padding: 1px 5px;
    border-radius: 3px;
    font-size: 10px;
  }

  /* Settings modal */
  .modal-overlay {
    display: none;
    position: fixed;
    top: 0; left: 0; right: 0; bottom: 0;
    background: rgba(0,0,0,0.6);
    z-index: 100;
    align-items: center;
    justify-content: center;
  }
  .modal-overlay.show { display: flex; }
  .modal {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 24px;
    max-width: 500px;
    width: 90%;
    max-height: 80vh;
    overflow-y: auto;
  }
  .modal h2 { font-size: 16px; margin-bottom: 16px; color: var(--accent); }
  .modal-close {
    float: right; background: none; border: none;
    color: var(--text-muted); font-size: 18px; cursor: pointer;
  }
  .modal-close:hover { color: var(--text); }
  .setting-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 10px 0;
    border-bottom: 1px solid var(--border);
    font-size: 13px;
  }
  .setting-row label { color: var(--text-muted); }
  .toggle {
    position: relative;
    width: 40px; height: 22px;
    background: var(--surface2);
    border-radius: 11px;
    cursor: pointer;
    border: 1px solid var(--border);
    transition: background 0.2s;
  }
  .toggle.on { background: var(--accent); border-color: var(--accent); }
  .toggle::after {
    content: '';
    position: absolute;
    width: 16px; height: 16px;
    border-radius: 50%;
    background: white;
    top: 2px; left: 2px;
    transition: transform 0.2s;
  }
  .toggle.on::after { transform: translateX(18px); }

  ::-webkit-scrollbar { width: 5px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }

  @media (max-width: 768px) {
    .sidebar { display: none; }
    .message { max-width: 95%; }
  }
</style>
</head>
<body>

<div class="header">
  <div class="header-left">
    <h1><span class="status-dot online" id="statusDot"></span> Workstation Assistant</h1>
    <span class="status-text" id="statusText">Ready</span>
  </div>
  <div class="header-controls">
    <button class="hdr-btn" onclick="toggleDryRun()" id="dryRunBtn">Dry Run</button>
    <button class="hdr-btn" onclick="openSettings()">Settings</button>
    <button class="hdr-btn" onclick="clearChat()">Clear</button>
    <button class="hdr-btn danger" onclick="doPanic()">Panic Stop</button>
  </div>
</div>

<div class="main-layout">
  <div class="sidebar">
    <div class="sidebar-section">
      <h3>Quick Actions</h3>
      <button class="quick-btn" onclick="qSend('Show me my Downloads folder')">Browse Downloads</button>
      <button class="quick-btn" onclick="qSend('Run git status')">Git Status</button>
      <button class="quick-btn" onclick="qSend('Find all TODOs in .')">Find TODOs</button>
      <button class="quick-btn" onclick="qSend('List workflows')">List Workflows</button>
      <button class="quick-btn" onclick="showSkills()">Show Skills</button>
      <button class="quick-btn" onclick="showLedger()">Audit Ledger</button>
    </div>
    <div class="sidebar-section">
      <h3>System</h3>
      <div id="sysInfo"></div>
    </div>
    <div class="sidebar-section">
      <h3>Session</h3>
      <div class="sys-info-item"><span>Messages</span><span class="val" id="msgCount">0</span></div>
      <div class="sys-info-item"><span>Actions run</span><span class="val" id="actionCount">0</span></div>
      <div class="sys-info-item"><span>Dry run</span><span class="val" id="dryRunStatus">OFF</span></div>
    </div>
  </div>

  <div class="chat-column">
    <div class="chat-container" id="chat"></div>
    <div class="input-area">
      <div class="input-row">
        <input type="text" id="userInput" placeholder="Talk to me... describe what you need"
               autocomplete="off" onkeydown="handleKey(event)">
        <button class="send-btn" onclick="sendMessage()" id="sendBtn">Send</button>
      </div>
      <div class="input-footer">
        <div class="typing-indicator" id="typing"></div>
        <div class="input-hints"><kbd>Enter</kbd> send &middot; <kbd>Esc</kbd> clear</div>
      </div>
    </div>
  </div>
</div>

<div class="modal-overlay" id="settingsModal">
  <div class="modal">
    <button class="modal-close" onclick="closeSettings()">&times;</button>
    <h2>Settings</h2>
    <div class="setting-row">
      <label>Dry Run Mode</label>
      <div class="toggle" id="settingDryRun" onclick="toggleDryRun()"></div>
    </div>
    <div class="setting-row">
      <label>Auto-approve LOW risk</label>
      <div class="toggle" id="settingAutoLow" onclick="toggleAutoLow()"></div>
    </div>
    <div class="setting-row">
      <label>Show capabilities</label>
      <div class="toggle on" id="settingShowCaps" onclick="toggleShowCaps()"></div>
    </div>
    <div style="margin-top:16px;font-size:12px;color:var(--text-dim);">
      Session-only settings. Edit <code>~/.assistant_bot/config.yaml</code> for persistence.
    </div>
  </div>
</div>

<script>
const chat=document.getElementById('chat'), inp=document.getElementById('userInput'),
      typing=document.getElementById('typing'), sendBtn=document.getElementById('sendBtn');
let dryRun=false, autoLow=false, showCaps=true, pending=null, stepStates={},
    msgCnt=0, actCnt=0;

function setStatus(s,t){document.getElementById('statusDot').className='status-dot '+s;document.getElementById('statusText').textContent=t;}
function handleKey(e){if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendMessage();}if(e.key==='Escape')inp.value='';}
function esc(t){const d=document.createElement('div');d.textContent=t;return d.innerHTML;}

function addMsg(role,content){
  const div=document.createElement('div');div.className='message '+role;
  const time=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});
  div.innerHTML=`<div class="bubble">${esc(content)}</div><div class="meta">${time}</div>`;
  chat.appendChild(div);chat.scrollTop=chat.scrollHeight;
  if(role==='user'){msgCnt++;document.getElementById('msgCount').textContent=msgCnt;}
  return div;
}
function addHtml(role,html){
  const div=document.createElement('div');div.className='message '+role;
  const time=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});
  div.innerHTML=`<div class="bubble">${html}</div><div class="meta">${time}</div>`;
  chat.appendChild(div);chat.scrollTop=chat.scrollHeight;return div;
}

function buildPlan(plan){
  const n=plan.actions.length;
  let h=`<div class="plan-card" id="plan-${plan.id}">`;
  h+=`<div class="plan-header"><h3>Execution Plan</h3><span class="step-count">${n} step${n!==1?'s':''}</span></div>`;
  plan.actions.forEach((a,i)=>{
    const bl=a.blocked?' step-denied':'';
    h+=`<div class="plan-step${bl}" id="s-${plan.id}-${i}">
      <span class="step-num">${i+1}</span>
      <div class="step-text">${esc(a.description)}${showCaps?`<span class="step-caps">${a.capabilities.join(', ')}</span>`:''}</div>
      <span class="risk-badge risk-${a.risk_level}">${a.risk_level}</span>`;
    if(!dryRun&&!a.blocked){
      h+=`<button class="step-action-btn step-approve" onclick="togStep('${plan.id}',${i},true)">&#10003;</button>`;
      h+=`<button class="step-action-btn step-deny" onclick="togStep('${plan.id}',${i},false)">&#10007;</button>`;
    }
    h+=`</div>`;
  });
  if(!dryRun&&plan.actions.some(a=>!a.blocked)){
    h+=`<div class="approval-bar">
      <button class="btn-approve" onclick="execApproved('${plan.id}')">Execute Approved</button>
      <button class="btn-approve" onclick="execAll('${plan.id}')">Approve All &amp; Execute</button>
      <button class="btn-deny" onclick="denyPlan()">Deny All</button></div>`;
  } else if(dryRun){
    h+='<div style="margin-top:12px;color:var(--yellow);font-size:12px;padding-top:10px;border-top:1px solid var(--border);">[DRY RUN] Plan only</div>';
  }
  return h+'</div>';
}

function togStep(pid,idx,approved){
  stepStates[`${pid}-${idx}`]=approved;
  const el=document.getElementById(`s-${pid}-${idx}`);
  el.className='plan-step '+(approved?'step-approved':'step-denied');
}

async function execAll(pid){
  if(!pending||pending.id!==pid)return;
  pending.actions.forEach((a,i)=>{if(!a.blocked)stepStates[`${pid}-${i}`]=true;});
  await execApproved(pid);
}

async function execApproved(pid){
  if(!pending||pending.id!==pid)return;
  const ids=[];
  pending.actions.forEach((a,i)=>{
    const k=`${pid}-${i}`;
    if(stepStates[k]===true||(!(k in stepStates)&&!a.blocked))ids.push(a.id);
  });
  if(!ids.length){addMsg('assistant','No actions approved.');return;}
  setStatus('busy','Executing...');typing.textContent=`Executing ${ids.length} action(s)...`;sendBtn.disabled=true;
  try{
    const r=await fetch('/api/execute',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({plan_id:pid,approved_ids:ids})});
    const d=await r.json();
    let html='';
    if(d.results){d.results.forEach(r=>{
      const cls=r.status==='ERROR'?'error':r.status==='BLOCKED'?'blocked':'';
      html+=`<div class="result-header">${esc(r.description)} [${r.status}]</div><div class="result-block ${cls}">${esc(r.detail)}</div>`;
      if(r.status==='SUCCESS')actCnt++;
    });document.getElementById('actionCount').textContent=actCnt;}
    addHtml('assistant',html);
  }catch(e){addMsg('assistant','Error: '+e.message);}
  pending=null;stepStates={};setStatus('online','Ready');typing.textContent='';sendBtn.disabled=false;
}

function denyPlan(){addMsg('assistant','Plan denied. No actions executed.');pending=null;stepStates={};}
function qSend(t){inp.value=t;sendMessage();}

async function sendMessage(){
  const text=inp.value.trim();if(!text)return;inp.value='';addMsg('user',text);
  sendBtn.disabled=true;setStatus('busy','Thinking...');typing.textContent='Thinking...';
  try{
    const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({message:text,dry_run:dryRun,auto_low:autoLow})});
    const d=await r.json();
    if(d.type==='conversational')addMsg('assistant',d.message);
    else if(d.type==='plan'){
      const ctx=d.context_msg?esc(d.context_msg)+'\n\n':'';
      addHtml('assistant',ctx+buildPlan(d.plan));
      if(!dryRun)pending=d.plan;
    }else if(d.type==='error')addMsg('assistant','Error: '+d.message);
    else if(d.type==='no_match')addMsg('assistant',d.message);
  }catch(e){addMsg('assistant','Connection error: '+e.message);}
  sendBtn.disabled=false;setStatus('online','Ready');typing.textContent='';inp.focus();
}

function toggleDryRun(){
  dryRun=!dryRun;document.getElementById('dryRunBtn').classList.toggle('active',dryRun);
  document.getElementById('dryRunStatus').textContent=dryRun?'ON':'OFF';
  const el=document.getElementById('settingDryRun');if(el)el.classList.toggle('on',dryRun);
  addMsg('assistant','Dry-run mode: '+(dryRun?'ON (plans only)':'OFF'));
}
function toggleAutoLow(){autoLow=!autoLow;document.getElementById('settingAutoLow').classList.toggle('on',autoLow);addMsg('assistant','Auto-approve LOW risk: '+(autoLow?'ON':'OFF'));}
function toggleShowCaps(){showCaps=!showCaps;document.getElementById('settingShowCaps').classList.toggle('on',showCaps);}
function openSettings(){document.getElementById('settingsModal').classList.add('show');}
function closeSettings(){document.getElementById('settingsModal').classList.remove('show');}
function clearChat(){chat.innerHTML='';addMsg('assistant',"Chat cleared. What can I help with?");}

async function showLedger(){
  const r=await fetch('/api/ledger');const d=await r.json();
  if(d.entries&&d.entries.length>0){let t='Recent audit log:\n\n';d.entries.forEach(e=>{t+=`[${e.timestamp.substring(0,19)}] ${e.status.padEnd(10)} ${e.description}\n`;});addMsg('assistant',t);}
  else addMsg('assistant','Audit ledger is empty.');
}
async function showSkills(){
  const r=await fetch('/api/skills');const d=await r.json();let t='Registered skills:\n\n';
  d.skills.forEach(s=>{t+=`  ${s.name.padEnd(15)} ${s.description}\n  ${''.padEnd(15)} Capabilities: ${s.capabilities}\n\n`;});addMsg('assistant',t);
}
async function doPanic(){
  setStatus('error','STOPPING');await fetch('/api/panic',{method:'POST'});
  addMsg('assistant','PANIC: All tasks stopped.');setTimeout(()=>setStatus('online','Ready'),2000);
}
async function loadSysInfo(){
  try{const r=await fetch('/api/sysinfo');const d=await r.json();let h='';
  for(const[k,v]of Object.entries(d))h+=`<div class="sys-info-item"><span>${k}</span><span class="val">${esc(String(v))}</span></div>`;
  document.getElementById('sysInfo').innerHTML=h;}catch(e){}
}

addMsg('assistant',"Hello! I'm your workstation assistant.\n\nI can help you manage files, run commands, search code, automate browsers, and more.\n\nUse the quick actions on the left, or just describe what you need.");
loadSysInfo();inp.focus();
</script>
</body>
</html>
"""


def create_app(config_path: str | None = None) -> Flask:
    """Create and configure the Flask web app."""
    app = Flask(__name__)
    app.secret_key = uuid.uuid4().hex

    config = load_config(config_path)
    policy = PolicyEngine(config=config)
    ledger = Ledger(config.ledger_path)
    memory = ConversationMemory()

    workflow_skill = WorkflowSkill(config.workflow_dir)
    scheduler_skill = SchedulerSkill(config.schedule_dir)
    browser_skill = BrowserSkill(
        headless=config.get("browser.headless", False),
        timeout_ms=config.get("browser.default_timeout_ms", 30000),
    )

    planner = Planner()
    planner.register_skill(FileSkill())
    planner.register_skill(ShellSkill(
        allowed_commands=config.allowed_shell_commands,
        denied_patterns=config.denied_shell_patterns,
    ))
    planner.register_skill(SearchSkill())
    planner.register_skill(browser_skill)
    planner.register_skill(AppWindowSkill())
    planner.register_skill(workflow_skill)
    planner.register_skill(scheduler_skill)

    pending_plans: dict[str, dict] = {}

    @app.route("/")
    def index():
        return render_template_string(HTML_TEMPLATE)

    @app.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json()
        message = data.get("message", "").strip()
        dry_run = data.get("dry_run", False)

        if not message:
            return jsonify({"type": "error", "message": "Empty message"})

        intent = parse_intent(message)
        context_msg = ""

        if intent.is_meta:
            memory.add_user(message, skill=intent.skill)
            memory.add_assistant(intent.conversational_response)
            return jsonify({
                "type": "conversational",
                "message": intent.conversational_response,
            })

        # Follow-up detection
        if memory.is_follow_up(message):
            enriched = memory.resolve_follow_up(message)
            if enriched != message:
                context_msg = f"Using context from our conversation..."
                intent = parse_intent(enriched)
                message = enriched

        planner_input = rewrite_for_planner(intent)
        if not planner_input:
            return jsonify({
                "type": "no_match",
                "message": (
                    "I'm not sure what you'd like me to do. Try being more specific:\n\n"
                    "  - \"Show me the files in my Downloads folder\"\n"
                    "  - \"Find all errors in this project\"\n"
                    "  - \"Run git status\"\n"
                    "  - \"Open https://example.com and extract headings\""
                ),
            })

        plan = planner.create_plan(planner_input, dry_run=dry_run)
        if not plan.actions:
            plan = planner.create_plan(message, dry_run=dry_run)

        if not plan.actions:
            return jsonify({
                "type": "no_match",
                "message": (
                    f"I understood '{intent.skill or 'general'}' but couldn't make a plan.\n\n"
                    "Try:\n"
                    "  - \"List files in C:\\Users\\YourName\\Downloads\"\n"
                    "  - \"Run git status\"\n"
                    "  - \"Search for TODO in .\""
                ),
            })

        for action in plan.actions:
            verdict = policy.check(action)
            action.risk_level = verdict.risk_level
            if not verdict.allowed:
                action.error = verdict.reason

        plan_id = uuid.uuid4().hex[:12]
        pending_plans[plan_id] = {"plan": plan}
        memory.add_user(message, skill=intent.skill, action=intent.action, path=intent.path)

        return jsonify({
            "type": "plan",
            "context_msg": context_msg,
            "plan": {
                "id": plan_id,
                "intent": plan.intent,
                "dry_run": dry_run,
                "actions": [
                    {
                        "id": a.id,
                        "description": a.description,
                        "skill": a.skill,
                        "risk_level": a.risk_level.value,
                        "capabilities": [c.value for c in a.required_capabilities],
                        "blocked": a.error is not None,
                        "block_reason": a.error,
                    }
                    for a in plan.actions
                ],
            },
        })

    @app.route("/api/execute", methods=["POST"])
    def execute():
        data = request.get_json()
        plan_id = data.get("plan_id", "")
        approved_ids = data.get("approved_ids", [])

        if plan_id not in pending_plans:
            return jsonify({"type": "error", "message": "Plan expired. Please re-submit."})

        stored = pending_plans.pop(plan_id)
        plan = stored["plan"]

        results = []
        for action in plan.actions:
            if action.error:
                results.append({
                    "action_id": action.id, "description": action.description,
                    "status": "BLOCKED", "detail": f"Blocked: {action.error}",
                })
                ledger.log(action, "BLOCKED", action.error)
                continue

            if action.id not in approved_ids:
                results.append({
                    "action_id": action.id, "description": action.description,
                    "status": "SKIPPED", "detail": "Not approved",
                })
                ledger.log(action, "SKIPPED")
                continue

            action.approved = True
            skill = planner.skills.get(action.skill)
            if not skill:
                results.append({
                    "action_id": action.id, "description": action.description,
                    "status": "ERROR", "detail": f"Skill '{action.skill}' not found",
                })
                continue

            try:
                result = skill.execute(action)
                action.result = result
                ledger.log(action, "SUCCESS", result[:500])
                results.append({
                    "action_id": action.id, "description": action.description,
                    "status": "SUCCESS", "detail": result,
                })
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                ledger.log(action, "ERROR", msg)
                results.append({
                    "action_id": action.id, "description": action.description,
                    "status": "ERROR", "detail": msg,
                })

        ok = len([r for r in results if r["status"] == "SUCCESS"])
        memory.add_assistant(f"Executed {ok} action(s)")
        return jsonify({"type": "results", "results": results})

    @app.route("/api/ledger")
    def get_ledger():
        return jsonify({"entries": ledger.tail(30)})

    @app.route("/api/skills")
    def get_skills():
        return jsonify({"skills": [
            {
                "name": name,
                "description": skill.description,
                "capabilities": ", ".join(c.value for c in skill.required_capabilities),
            }
            for name, skill in planner.skills.items()
        ]})

    @app.route("/api/sysinfo")
    def sysinfo():
        return jsonify({
            "OS": platform.system(),
            "Version": platform.version()[:30],
            "Python": platform.python_version(),
            "Machine": platform.machine(),
            "User": os.environ.get("USER", os.environ.get("USERNAME", "?")),
            "Home": str(Path.home()),
        })

    @app.route("/api/panic", methods=["POST"])
    def do_panic():
        scheduler_skill.stop_all()
        try:
            browser_skill.close()
        except Exception:
            pass
        return jsonify({"status": "stopped"})

    @app.route("/api/memory", methods=["POST"])
    def clear_memory():
        memory.clear()
        return jsonify({"status": "cleared"})

    return app


def run_web(config_path: str | None = None, port: int = 5000, debug: bool = False):
    """Launch the web UI and auto-open the browser."""
    app = create_app(config_path)
    url = f"http://localhost:{port}"
    print(f"\n  Workstation Assistant Web UI")
    print(f"  Opening browser to: {url}")
    print(f"  Press Ctrl+C to stop\n")

    def _open():
        import time
        time.sleep(1.2)
        webbrowser.open(url)

    threading.Thread(target=_open, daemon=True).start()
    app.run(host="127.0.0.1", port=port, debug=debug)
