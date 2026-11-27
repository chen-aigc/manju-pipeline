/**
 * 新版前端入口。
 *
 * 和旧前端的区别：
 *   · 模块化：api / utils / router / views 各管一块
 *   · 无构建：原生 ES module，浏览器直接跑
 *   · 不污染全局：旧前端有 131 个全局函数，这里没有
 */
import { start, route } from './router.js';
import * as home from './views/home.js';
import * as job from './views/job.js';
import * as chapter from './views/chapter.js';
import * as monitor from './views/monitor.js';
import * as audit from './views/audit.js';
import * as logs from './views/logs.js';
import * as usage from './views/usage.js';
import * as resources from './views/resources.js';
import * as trash from './views/trash.js';
import * as settings from './views/settings.js';
import * as memory from './views/memory.js';
import * as snapshots from './views/snapshots.js';
import * as versions from './views/versions.js';
import * as assets from './views/assets.js';
import * as story from './views/story.js';
import * as users from './views/users.js';
import * as ext3d from './views/ext3d.js';
import * as radio from './views/radio.js';

// 导航按用途分三组，折叠显示。顺序即组内顺序。
route('home', { label: '总览', group: '内容', render: home.render });
route('chapter', { label: '成片', group: '内容', render: chapter.render });
route('audit', { label: '审核', group: '内容', render: audit.render });
route('logs', { label: '日志', group: '内容', render: logs.render });
route('story', { label: '剧情', group: '内容', render: story.render });
route('assets', { label: '素材', group: '内容', render: assets.render });

route('job', { label: '任务', group: '运维', render: job.render });
route('monitor', { label: '监控', group: '运维', render: monitor.render });
route('usage', { label: '用量', group: '运维', render: usage.render });
route('resources', { label: '资源', group: '运维', render: resources.render });
route('trash', { label: '回收站', group: '运维', render: trash.render });
route('snapshots', { label: '快照', group: '运维', render: snapshots.render });
route('versions', { label: '版本', group: '运维', render: versions.render });
route('users', { label: '用户', group: '运维', render: users.render });

route('memory', { label: '记忆', group: '系统', render: memory.render });
route('radio', { label: '电台', group: '系统', render: radio.render });
route('ext3d', { label: '3D 场景', group: '系统', render: ext3d.render });
route('settings', { label: '设置', group: '系统', render: settings.render });

start('home');

// 开发期提示：如果页面行为像是旧的，先确认浏览器没缓存。
console.log('[manju] 新前端已加载 v2，页面:', location.hash);
