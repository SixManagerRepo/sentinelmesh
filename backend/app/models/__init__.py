# -*- coding: utf-8 -*-
"""
Modelos SQLAlchemy para SentinelMesh.

Define las entidades: User, Agent, Metric, Alert, Report con sus relaciones.
Usa SQLAlchemy 2.0 style con type hints.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import List, Optional, Dict, Any

from sqlalchemy import (
    String, Integer, Float, Boolean, DateTime, Text, ForeignKey,
    func, Index, UniqueConstraint, Enum as SQLEnum, JSON
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base declarativa para todos los modelos."""
    
    # Campos comunes
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )


# ============================================================================
# Enums
# ============================================================================

class UserRole(str, PyEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class AgentStatus(str, PyEnum):
    PENDING = "pending"
    ONLINE = "online"
    OFFLINE = "offline"
    WARNING = "warning"


class AlertSeverity(str, PyEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(str, PyEnum):
    FIRING = "firing"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


# ============================================================================
# User
# ============================================================================

class User(Base):
    """Usuario del sistema (admin, analyst, viewer)."""
    
    __tablename__ = "users"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SQLEnum(UserRole),
        default=UserRole.VIEWER,
        nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret: Mapped[Optional[str]] = mapped_column(String(255))
    
    # Relaciones
    alerts_acknowledged: Mapped[List["Alert"]] = relationship(
        "Alert",
        back_populates="acknowledged_by",
        foreign_keys="Alert.acknowledged_by_id"
    )
    reports: Mapped[List["Report"]] = relationship("Report", back_populates="created_by")
    
    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role.value})>"


# ============================================================================
# Agent
# ============================================================================

class Agent(Base):
    """Agente instalado en un endpoint."""
    
    __tablename__ = "agents"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Identificación
    hostname: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))
    mac_address: Mapped[Optional[str]] = mapped_column(String(17))
    
    # Sistema
    os_type: Mapped[str] = mapped_column(String(50), nullable=False)  # linux, windows, macos
    os_version: Mapped[str] = mapped_column(String(100), nullable=False)
    arch: Mapped[str] = mapped_column(String(20), nullable=False)  # amd64, arm64
    agent_version: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Seguridad
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    
    # Clasificación
    site: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    department: Mapped[Optional[str]] = mapped_column(String(100))
    labels: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict)
    
    # Estado
    status: Mapped[AgentStatus] = mapped_column(
        SQLEnum(AgentStatus),
        default=AgentStatus.PENDING,
        nullable=False,
        index=True
    )
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    
    # Configuración
    config: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict)
    capabilities: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: {
            "cpu_monitoring": True,
            "memory_monitoring": True,
            "disk_monitoring": True,
            "network_monitoring": True
        }
    )
    
    # Relaciones
    metrics: Mapped[List["Metric"]] = relationship(
        "Metric",
        back_populates="agent",
        cascade="all, delete-orphan"
    )
    alerts: Mapped[List["Alert"]] = relationship(
        "Alert",
        back_populates="agent",
        cascade="all, delete-orphan"
    )
    
    __table_args__ = (
        Index("ix_agents_status_site", "status", "site"),
    )
    
    def __repr__(self) -> str:
        return f"<Agent {self.hostname} ({self.status.value})>"


# ============================================================================
# Metric
# ============================================================================

class Metric(Base):
    """Métricas del sistema recolectadas por agentes.
    
    Esta tabla usa TimescaleDB para series temporales.
    """
    
    __tablename__ = "metrics"
    
    # Clave primaria compuesta con timestamp para TimescaleDB
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        primary_key=True
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE"),
        primary_key=True
    )
    
    # CPU
    cpu_percent: Mapped[Optional[float]] = mapped_column(Float)
    cpu_user: Mapped[Optional[float]] = mapped_column(Float)
    cpu_system: Mapped[Optional[float]] = mapped_column(Float)
    cpu_cores: Mapped[Optional[int]] = mapped_column(Integer)
    
    # Memoria (en bytes)
    mem_total: Mapped[Optional[int]] = mapped_column(Integer)
    mem_used: Mapped[Optional[int]] = mapped_column(Integer)
    mem_free: Mapped[Optional[int]] = mapped_column(Integer)
    mem_cached: Mapped[Optional[int]] = mapped_column(Integer)
    mem_buffers: Mapped[Optional[int]] = mapped_column(Integer)
    mem_percent: Mapped[Optional[float]] = mapped_column(Float)
    
    # Disco
    disk_total: Mapped[Optional[int]] = mapped_column(Integer)
    disk_used: Mapped[Optional[int]] = mapped_column(Integer)
    disk_free: Mapped[Optional[int]] = mapped_column(Integer)
    disk_percent: Mapped[Optional[float]] = mapped_column(Float)
    
    # Load average
    load_1min: Mapped[Optional[float]] = mapped_column(Float)
    load_5min: Mapped[Optional[float]] = mapped_column(Float)
    load_15min: Mapped[Optional[float]] = mapped_column(Float)
    
    # Network
    net_rx_bytes_sec: Mapped[Optional[int]] = mapped_column(Integer)
    net_tx_bytes_sec: Mapped[Optional[int]] = mapped_column(Integer)
    net_rx_packets_sec: Mapped[Optional[int]] = mapped_column(Integer)
    net_tx_packets_sec: Mapped[Optional[int]] = mapped_column(Integer)
    
    # Procesos
    processes_total: Mapped[Optional[int]] = mapped_column(Integer)
    processes_running: Mapped[Optional[int]] = mapped_column(Integer)
    processes_sleeping: Mapped[Optional[int]] = mapped_column(Integer)
    
    # Metadata
    labels: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict)
    
    # Relaciones
    agent: Mapped["Agent"] = relationship("Agent", back_populates="metrics")
    
    __table_args__ = (
        Index("ix_metrics_agent_time", "agent_id", "timestamp"),
    )
    
    def __repr__(self) -> str:
        return f"<Metric {self.agent_id} @ {self.timestamp}>"


# ============================================================================
# Alert
# ============================================================================

class Alert(Base):
    """Alerta generada por el sistema o manualmente."""
    
    __tablename__ = "alerts"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Origen
    agent_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    rule_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="SET NULL"),
        nullable=True
    )
    
    # Contenido
    severity: Mapped[AlertSeverity] = mapped_column(
        SQLEnum(AlertSeverity),
        nullable=False,
        index=True
    )
    status: Mapped[AlertStatus] = mapped_column(
        SQLEnum(AlertStatus),
        default=AlertStatus.FIRING,
        nullable=False,
        index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Datos del trigger
    trigger_value: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict)
    trigger_metric: Mapped[Optional[str]] = mapped_column(String(100))
    trigger_threshold: Mapped[Optional[float]] = mapped_column(Float)
    
    # Timestamps
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    
    # Relaciones
    agent: Mapped["Agent"] = relationship("Agent", back_populates="alerts")
    acknowledged_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id"),
        nullable=True
    )
    acknowledged_by: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="alerts_acknowledged",
        foreign_keys=[acknowledged_by_id]
    )
    
    __table_args__ = (
        Index("ix_alerts_status_severity", "status", "severity"),
        Index("ix_alerts_triggered_at", "triggered_at"),
    )
    
    def __repr__(self) -> str:
        return f"<Alert {self.id} ({self.severity.value}: {self.status.value})>"


# ============================================================================
# AlertRule
# ============================================================================

class AlertRule(Base):
    """Regla para generación automática de alertas."""
    
    __tablename__ = "alert_rules"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Condición
    metric: Mapped[str] = mapped_column(String(100), nullable=False)  # cpu_percent, mem_percent
    operator: Mapped[str] = mapped_column(String(10), nullable=False)  # >, <, ==, >=
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=5)
    
    # Configuración
    severity: Mapped[AlertSeverity] = mapped_column(
        SQLEnum(AlertSeverity),
        nullable=False
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Scope (a qué agentes aplica)
    agent_filter: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        default=dict  # {"site": "datacenter-1", "department": "infra"}
    )
    
    # Notificaciones
    notifications: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: {
            "email": [],
            "slack": [],
            "webhook": []
        }
    )
    
    def __repr__(self) -> str:
        return f"<AlertRule {self.name} ({self.metric} {self.operator} {self.threshold})>"


# ============================================================================
# Report
# ============================================================================

class Report(Base):
    """Reporte generado automáticamente o manualmente."""
    
    __tablename__ = "reports"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # availability, security, compliance, custom
    
    # Período
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    
    # Estado
    status: Mapped[str] = mapped_column(
        String(50),
        default="pending"  # pending, generating, completed, failed
    )
    
    # Archivos generados
    files: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: {
            "pdf": None,
            "html": None,
            "csv": None
        }
    )
    
    # Metadata
    filters: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict)
    generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    
    # Relaciones
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False
    )
    created_by: Mapped["User"] = relationship("User", back_populates="reports")
    
    def __repr__(self) -> str:
        return f"<Report {self.name} ({self.status})>"


# ============================================================================
# AuditLog (para compliance)
# ============================================================================

class AuditLog(Base):
    """Log de auditoría de todas las acciones."""
    
    __tablename__ = "audit_logs"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Quién
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    user_email: Mapped[Optional[str]] = mapped_column(String(255))
    
    # Qué
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    
    # Detalles
    details: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict)
    
    # De dónde
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))
    user_agent: Mapped[Optional[str]] = mapped_column(Text)
    
    # Timestamp
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True
    )
    
    __table_args__ = (
        Index("ix_audit_logs_user_action", "user_id", "action"),
    )
    
    def __repr__(self) -> str:
        return f"<AuditLog {self.action} on {self.resource_type}>"
