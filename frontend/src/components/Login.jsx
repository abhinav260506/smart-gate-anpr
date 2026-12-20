import React, { useState } from 'react';
import { ShieldCheck, LogIn } from 'lucide-react';
import { api } from '../services/api';

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res = await api.login(username.trim(), password);
      onLogin(res.user);
    } catch (err) {
      setError(err.message || 'Login failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '20px' }}>
      <form onSubmit={submit} className="glass-panel" style={{ width: '100%', maxWidth: '380px', padding: '32px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '8px' }}>
          <div style={{
            background: 'linear-gradient(135deg, #06b6d4 0%, #3b82f6 100%)',
            width: '42px', height: '42px', borderRadius: '10px',
            display: 'flex', alignItems: 'center', justifyContent: 'center'
          }}>
            <ShieldCheck size={26} color="#ffffff" />
          </div>
          <div>
            <h1 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.2rem', fontWeight: 800 }}>
              VIGIL-GATE <span style={{ color: 'var(--color-cyan)' }}>ANPR</span>
            </h1>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Sign in to the security dashboard</p>
          </div>
        </div>

        <label style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
          Username
          <input className="form-input" autoFocus autoComplete="username" value={username}
                 onChange={(e) => setUsername(e.target.value)} required />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
          Password
          <input className="form-input" type="password" autoComplete="current-password" value={password}
                 onChange={(e) => setPassword(e.target.value)} required />
        </label>

        {error && (
          <div role="alert" style={{ color: '#f87171', fontSize: '0.82rem' }}>{error}</div>
        )}

        <button type="submit" className="btn-primary" disabled={busy} style={{ justifyContent: 'center' }}>
          <LogIn size={16} /> {busy ? 'Signing in...' : 'Sign in'}
        </button>
      </form>
    </div>
  );
}
