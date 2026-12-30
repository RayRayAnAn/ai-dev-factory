export function boardLabel(slug?: string | null): string {
  return slug ? '看板已绑定' : '看板未绑定'
}

export function workspaceStatus(root?: string | null): string {
  return root ? '项目目录已创建' : '读取中'
}

export function profileLabel(profile?: string | null): string {
  return profile ? 'Hermes 已创建' : 'Hermes 未创建'
}

export function agentStatusLabel(status?: string | null): string {
  if (status === 'configured') return '已配置'
  if (status === 'unlinked') return '未创建 profile'
  return status || '未知状态'
}

export function projectionStatusLabel(status?: string | null): string {
  switch (status) {
    case 'ok': return '看板已连接'
    case 'connected_empty': return '看板空态（真实）'
    case 'adapter_unavailable': return '看板不可用'
    case 'schema_mismatch': return '看板结构不匹配'
    default: return status ? status : '读取中'
  }
}

export function projectionTaskStatusLabel(status?: string | null): string {
  switch (status) {
    case 'needs_you': return '需要你'
    case 'working': return '进行中'
    case 'running': return '进行中'
    case 'review': return '审查中'
    case 'idle': return '待派发/未领取'
    case 'resolved': return '已完成'
    case 'done': return '已完成'
    case 'archived': return '已归档'
    case 'blocked': return '阻塞'
    default: return status ? status : '状态未知'
  }
}
