import React, { useState, useEffect } from 'react';
import { BarChart3, TrendingUp, ShieldCheck, AlertOctagon, Car, Activity, RefreshCw } from 'lucide-react';
import { api } from '../services/api';

export default function AnalyticsPanel() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchStats = async () => {
    try {
      const data = await api.getStats();
      setStats(data);
    } catch (err) {
      console.error('Failed to load stats:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
  }, []);

  if (loading) {
    return (
      <div className="glass-panel" style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
        Loading security analytics...
      </div>
    );
  }

  const s = stats?.summary || {};
  const deptDist = stats?.department_distribution || [];
  const vehTypes = stats?.vehicle_types || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Stat KPI Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
        {/* Total Processed */}
        <div className="glass-panel" style={{ padding: '20px', display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{ background: 'rgba(56, 189, 248, 0.15)', padding: '14px', borderRadius: '12px', border: '1px solid rgba(56, 189, 248, 0.3)' }}>
            <Activity size={24} color="#38bdf8" />
          </div>
          <div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Total Ingress</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 800, fontFamily: 'var(--font-heading)', color: 'var(--text-primary)' }}>
              {s.total_detections || 0}
            </div>
            <div style={{ fontSize: '0.72rem', color: '#38bdf8' }}>Vehicles Screened</div>
          </div>
        </div>

        {/* Authorized Rate */}
        <div className="glass-panel" style={{ padding: '20px', display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{ background: 'rgba(16, 185, 129, 0.15)', padding: '14px', borderRadius: '12px', border: '1px solid rgba(16, 185, 129, 0.3)' }}>
            <ShieldCheck size={24} color="#10b981" />
          </div>
          <div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Authorized Access</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 800, fontFamily: 'var(--font-heading)', color: '#34d399' }}>
              {s.auth_rate_percent || 0}%
            </div>
            <div style={{ fontSize: '0.72rem', color: '#34d399' }}>{s.authorized_count || 0} Whitelist Clearances</div>
          </div>
        </div>

        {/* Security Alerts */}
        <div className="glass-panel" style={{ padding: '20px', display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{ background: 'rgba(239, 68, 68, 0.15)', padding: '14px', borderRadius: '12px', border: '1px solid rgba(239, 68, 68, 0.3)' }}>
            <AlertOctagon size={24} color="#ef4444" />
          </div>
          <div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Security Alerts</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 800, fontFamily: 'var(--font-heading)', color: '#f87171' }}>
              {s.unknown_alerts_count || 0}
            </div>
            <div style={{ fontSize: '0.72rem', color: '#f87171' }}>Unregistered / Intercepted</div>
          </div>
        </div>

        {/* Whitelist Strength */}
        <div className="glass-panel" style={{ padding: '20px', display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{ background: 'rgba(168, 85, 247, 0.15)', padding: '14px', borderRadius: '12px', border: '1px solid rgba(168, 85, 247, 0.3)' }}>
            <Car size={24} color="#a855f7" />
          </div>
          <div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Registered Fleet</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 800, fontFamily: 'var(--font-heading)', color: 'var(--text-primary)' }}>
              {s.active_whitelisted || 0}
            </div>
            <div style={{ fontSize: '0.72rem', color: '#c084fc' }}>Active Staff & Passholders</div>
          </div>
        </div>
      </div>

      {/* Two-Column Visual Distribution Graphs */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))', gap: '20px' }}>
        {/* Department Access Volume */}
        <div className="glass-panel" style={{ padding: '24px' }}>
          <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.1rem', fontWeight: 700, marginBottom: '16px' }}>
            Authorized Vehicles by Department
          </h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {deptDist.map((item, idx) => {
              const maxCount = Math.max(...deptDist.map(d => d.count), 1);
              const pct = Math.round((item.count / maxCount) * 100);
              return (
                <div key={idx}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.84rem', marginBottom: '6px' }}>
                    <span style={{ color: 'var(--text-primary)', fontWeight: 500 }}>{item.department}</span>
                    <span style={{ color: '#38bdf8', fontWeight: 700 }}>{item.count} vehicles</span>
                  </div>
                  <div style={{ width: '100%', height: '8px', background: 'rgba(255,255,255,0.06)', borderRadius: '4px', overflow: 'hidden' }}>
                    <div style={{
                      width: `${pct}%`,
                      height: '100%',
                      background: 'linear-gradient(90deg, #0284c7 0%, #38bdf8 100%)',
                      borderRadius: '4px'
                    }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Vehicle Types Breakdown */}
        <div className="glass-panel" style={{ padding: '24px' }}>
          <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.1rem', fontWeight: 700, marginBottom: '16px' }}>
            Traffic Category Distribution
          </h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {vehTypes.map((item, idx) => {
              const totalV = vehTypes.reduce((acc, cur) => acc + cur.count, 0) || 1;
              const pct = Math.round((item.count / totalV) * 100);
              const colors = ['#10b981', '#3b82f6', '#f59e0b', '#a855f7'];
              const color = colors[idx % colors.length];

              return (
                <div key={idx}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.84rem', marginBottom: '6px' }}>
                    <span style={{ color: 'var(--text-primary)', fontWeight: 500 }}>{item.type}</span>
                    <span style={{ color: color, fontWeight: 700 }}>{item.count} ({pct}%)</span>
                  </div>
                  <div style={{ width: '100%', height: '8px', background: 'rgba(255,255,255,0.06)', borderRadius: '4px', overflow: 'hidden' }}>
                    <div style={{
                      width: `${pct}%`,
                      height: '100%',
                      backgroundColor: color,
                      borderRadius: '4px'
                    }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
