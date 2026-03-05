import { useEffect, useState } from 'react'
import { Activity, AlertCircle, CheckCircle, Server, Wifi, WifiOff } from 'lucide-react'

// Tipos
interface Agent {
  id: string
  hostname: string
  status: 'online' | 'offline' | 'warning'
  ipAddress?: string
  osType: string
  lastHeartbeat: string
  metrics?: {
    cpu: number
    memory: number
    disk: number
  }
}

// Componente de tarjeta de agente
function AgentCard({ agent }: { agent: Agent }) {
  const statusColors = {
    online: 'bg-green-500',
    warning: 'bg-yellow-500',
    offline: 'bg-red-500'
  }
  
  const statusIcons = {
    online: CheckCircle,
    warning: AlertCircle,
    offline: WifiOff
  }
  
  const StatusIcon = statusIcons[agent.status]
  
  return (
    <div className="bg-gray-800 rounded-lg p-6 border border-gray-700 hover:border-gray-600 transition-all">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className={`w-3 h-3 rounded-full ${statusColors[agent.status]}`} />
          <div>
            <h3 className="font-semibold text-white">{agent.hostname}</h3>
            <p className="text-sm text-gray-400">{agent.ipAddress || 'IP no disponible'}</p>
          </div>
        </div>
        <StatusIcon className={`w-5 h-5 ${statusColors[agent.status].replace('bg-', 'text-')}`} />
      </div>
      
      <div className="mt-4 flex items-center gap-2 text-sm text-gray-400">
        <Server className="w-4 h-4" />
        <span>{agent.osType}</span>
      </div>
      
      {agent.metrics && (
        <div className="mt-4 grid grid-cols-3 gap-2">
          <MetricBar label="CPU" value={agent.metrics.cpu} color="blue" />
          <MetricBar label="RAM" value={agent.metrics.memory} color="purple" />
          <MetricBar label="Disk" value={agent.metrics.disk} color="orange" />
        </div>
      )}
      
      <div className="mt-4 text-xs text-gray-500">
        Último heartbeat: {new Date(agent.lastHeartbeat).toLocaleTimeString()}
      </div>
    </div>
  )
}

// Componente de barra de métrica
function MetricBar({ 
  label, 
  value, 
  color 
}: { 
  label: string
  value: number
  color: 'blue' | 'purple' | 'orange'
}) {
  const colorClasses = {
    blue: 'bg-blue-500',
    purple: 'bg-purple-500',
    orange: 'bg-orange-500'
  }
  
  const getColorByValue = (v: number) => {
    if (v > 90) return 'bg-red-500'
    if (v > 70) return 'bg-yellow-500'
    return colorClasses[color]
  }
  
  return (
    <div className="text-center">
      <div className="text-xs text-gray-400 mb-1">{label}</div>
      <div className="h-2 bg-gray-700 rounded-full overflow-hidden">
        <div 
          className={`h-full transition-all duration-500 ${getColorByValue(value)}`}
          style={{ width: `${Math.min(value, 100)}%` }}
        />
      </div>
      <div className="text-xs text-gray-500 mt-1">{value.toFixed(1)}%</div>
    </div>
  )
}

// Componente de estadísticas
function StatsCard({ 
  title, 
  value, 
  icon: Icon, 
  color 
}: { 
  title: string
  value: number
  icon: React.ElementType
  color: string
}) {
  return (
    <div className="bg-gray-800 rounded-lg p-6 border border-gray-700">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-gray-400 text-sm">{title}</p>
          <p className="text-2xl font-bold text-white mt-1">{value}</p>
        </div>
        <div className={`p-3 rounded-lg ${color}`}>
          <Icon className="w-6 h-6 text-white" />
        </div>
      </div>
    </div>
  )
}

// Dashboard principal
export default function Dashboard() {
  const [agents, setAgents] = useState<Agent[]>([
    // Datos de ejemplo
    {
      id: '1',
      hostname: 'web-server-01',
      status: 'online',
      ipAddress: '192.168.1.100',
      osType: 'Ubuntu 22.04',
      lastHeartbeat: new Date().toISOString(),
      metrics: { cpu: 45.2, memory: 62.5, disk: 78.0 }
    },
    {
      id: '2',
      hostname: 'db-server-01',
      status: 'warning',
      ipAddress: '192.168.1.101',
      osType: 'CentOS 8',
      lastHeartbeat: new Date(Date.now() - 120000).toISOString(),
      metrics: { cpu: 89.5, memory: 91.2, disk: 45.0 }
    },
    {
      id: '3',
      hostname: 'app-server-02',
      status: 'offline',
      ipAddress: '192.168.1.102',
      osType: 'Windows Server 2022',
      lastHeartbeat: new Date(Date.now() - 600000).toISOString()
    }
  ])
  
  const [wsConnected, setWsConnected] = useState(false)
  
  // Conectar WebSocket
  useEffect(() => {
    const ws = new WebSocket('ws://localhost:8000/ws/dashboard')
    
    ws.onopen = () => {
      console.log('WebSocket conectado')
      setWsConnected(true)
    }
    
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data)
      console.log('Mensaje recibido:', data)
      
      // Actualizar estado según tipo de mensaje
      if (data.type === 'agent_status_changed') {
        setAgents(prev => prev.map(agent => 
          agent.id === data.agent_id 
            ? { ...agent, status: data.status }
            : agent
        ))
      } else if (data.type === 'initial_state') {
        // Mapear datos iniciales
        setAgents(data.agents.map((a: any) => ({
          id: a.agent_id,
          hostname: a.metadata?.hostname || a.agent_id,
          status: a.status,
          ipAddress: a.metadata?.ip_address,
          osType: a.metadata?.os_type || 'Unknown',
          lastHeartbeat: a.last_heartbeat,
          metrics: a.metadata?.metrics
        })))
      }
    }
    
    ws.onclose = () => {
      console.log('WebSocket desconectado')
      setWsConnected(false)
    }
    
    ws.onerror = (error) => {
      console.error('WebSocket error:', error)
    }
    
    return () => ws.close()
  }, [])
  
  // Calcular estadísticas
  const stats = {
    total: agents.length,
    online: agents.filter(a => a.status === 'online').length,
    warning: agents.filter(a => a.status === 'warning').length,
    offline: agents.filter(a => a.status === 'offline').length
  }
  
  return (
    <div className="min-h-screen bg-gray-900">
      {/* Header */}
      <header className="bg-gray-800 border-b border-gray-700">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Activity className="w-8 h-8 text-blue-500" />
              <h1 className="text-xl font-bold text-white">SentinelMesh Dashboard</h1>
            </div>
            <div className="flex items-center gap-2">
              {wsConnected ? (
                <>
                  <Wifi className="w-5 h-5 text-green-500" />
                  <span className="text-sm text-green-500">Conectado</span>
                </>
              ) : (
                <>
                  <WifiOff className="w-5 h-5 text-red-500" />
                  <span className="text-sm text-red-500">Desconectado</span>
                </>
              )}
            </div>
          </div>
        </div>
      </header>
      
      {/* Contenido */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Estadísticas */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
          <StatsCard 
            title="Total Agentes" 
            value={stats.total} 
            icon={Server} 
            color="bg-blue-600" 
          />
          <StatsCard 
            title="Online" 
            value={stats.online} 
            icon={CheckCircle} 
            color="bg-green-600" 
          />
          <StatsCard 
            title="Warning" 
            value={stats.warning} 
            icon={AlertCircle} 
            color="bg-yellow-600" 
          />
          <StatsCard 
            title="Offline" 
            value={stats.offline} 
            icon={WifiOff} 
            color="bg-red-600" 
          />
        </div>
        
        {/* Grid de agentes */}
        <div>
          <h2 className="text-lg font-semibold text-white mb-4">Estado de Agentes</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {agents.map(agent => (
              <AgentCard key={agent.id} agent={agent} />
            ))}
          </div>
          
          {agents.length === 0 && (
            <div className="text-center py-12">
              <Server className="w-12 h-12 text-gray-600 mx-auto mb-4" />
              <p className="text-gray-400">No hay agentes conectados</p>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
