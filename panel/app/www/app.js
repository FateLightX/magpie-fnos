(function () {
  'use strict';

  var POLL_MS = 3000;
  var UPDATE_TTL_MS = 10 * 60 * 1000;
  var state = {
    status: null,
    loading: false,
    checking: false,
    autoChecked: false,
    lastError: '',
    gatewayUrl: 'http://127.0.0.1:3425',
    toastTimer: null
  };

  function $(id) {
    return document.getElementById(id);
  }

  function hostName() {
    return location.hostname || '10.0.0.5';
  }

  function formattedHost() {
    var host = hostName();
    return host.indexOf(':') >= 0 && host.charAt(0) !== '[' ? '[' + host + ']' : host;
  }

  function webUrl(port) {
    var safePort = Number(port) > 0 && Number(port) <= 65535 ? Number(port) : 3430;
    return 'http://' + formattedHost() + ':' + safePort + '/';
  }

  function safeUrl(value, fallback) {
    try {
      var parsed = new URL(String(value || ''), location.href);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
        return parsed.href;
      }
    } catch (err) {
      // fall through
    }
    return fallback;
  }

  function formatBytesParts(bytes) {
    var value = Number(bytes);
    if (!isFinite(value) || value < 0) {
      return { value: '—', unit: 'MB' };
    }
    if (value >= 1073741824) {
      return { value: (value / 1073741824).toFixed(2), unit: 'GB' };
    }
    if (value >= 1048576) {
      return { value: (value / 1048576).toFixed(1), unit: 'MB' };
    }
    if (value >= 1024) {
      return { value: (value / 1024).toFixed(1), unit: 'KB' };
    }
    return { value: String(Math.round(value)), unit: 'B' };
  }

  function formatDuration(seconds) {
    var total = Number(seconds);
    if (!isFinite(total) || total < 0) {
      return '—';
    }
    total = Math.floor(total);
    var days = Math.floor(total / 86400);
    var hours = Math.floor((total % 86400) / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var secs = total % 60;
    if (days > 0) {
      return days + ' 天 ' + hours + ' 小时';
    }
    if (hours > 0) {
      return hours + ' 小时 ' + minutes + ' 分';
    }
    if (minutes > 0) {
      return minutes + ' 分 ' + secs + ' 秒';
    }
    return secs + ' 秒';
  }

  function pad2(value) {
    return String(value).padStart(2, '0');
  }

  function formatDateTime(iso) {
    if (!iso) {
      return '—';
    }
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return '—';
    }
    return date.getFullYear() + '-' + pad2(date.getMonth() + 1) + '-' + pad2(date.getDate()) +
      ' ' + pad2(date.getHours()) + ':' + pad2(date.getMinutes());
  }

  function formatRelative(iso) {
    if (!iso) {
      return '—';
    }
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return '—';
    }
    var seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
    if (seconds < 15) {
      return '刚刚';
    }
    if (seconds < 60) {
      return seconds + ' 秒前';
    }
    if (seconds < 3600) {
      return Math.floor(seconds / 60) + ' 分钟前';
    }
    if (seconds < 86400) {
      return Math.floor(seconds / 3600) + ' 小时前';
    }
    return formatDateTime(iso);
  }

  function showToast(message) {
    var toast = $('toast');
    if (!toast) {
      return;
    }
    clearTimeout(state.toastTimer);
    toast.textContent = message;
    toast.classList.add('show');
    state.toastTimer = setTimeout(function () {
      toast.classList.remove('show');
    }, 2200);
  }

  async function copyText(text, successMessage) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        var area = document.createElement('textarea');
        area.value = text;
        area.setAttribute('readonly', '');
        area.style.position = 'fixed';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.select();
        document.execCommand('copy');
        area.remove();
      }
      showToast(successMessage);
    } catch (err) {
      showToast('复制失败，请手动复制：' + text);
    }
  }

  function gatewayCopyUrl() {
    var raw = String(state.gatewayUrl || 'http://127.0.0.1:3425').trim();
    if (/^https?:\/\//i.test(raw)) {
      return raw;
    }
    return 'http://' + raw;
  }

  function setStatusTag(element, text, className) {
    if (!element) {
      return;
    }
    element.textContent = text;
    element.className = 'status-tag ' + className;
  }

  function setDepTag(element, text, className) {
    if (!element) {
      return;
    }
    element.textContent = text;
    element.className = 'dep-tag' + (className ? ' ' + className : '');
  }

  function applyStatus(status) {
    if (!status) {
      return;
    }
    state.status = status;
    var magpie = status.magpie || {};
    var arch = magpie.arch || {};
    var web = magpie.web || {};
    var gateway = magpie.gateway || {};
    var paths = magpie.paths || {};
    var panel = status.panel || {};
    var deps = status.dependencies || {};
    var bun = deps.bun || {};
    var binary = deps.binary || {};

    $('panelVersion').textContent = '面板 v' + (panel.version || '1.0.0');
    $('panelEntry').textContent = panel.gateway_prefix || '/app/magpie-dashboard';

    var health = magpie.health || 'stopped';
    var pill = $('statusPill');
    pill.className = 'status-pill' + (health === 'degraded' ? ' warn' : health === 'stopped' ? ' stopped' : '');
    $('statusText').textContent = health === 'healthy' ? '运行中' : health === 'degraded' ? '异常' : '已停止';

    if (magpie.pid) {
      var modelText = Number.isInteger(magpie.models) ? magpie.models + ' 个模型' : '模型数未知';
      $('heroMeta').textContent = 'PID ' + magpie.pid + ' · ' + modelText;
    } else {
      $('heroMeta').textContent = '未检测到 magpie 进程';
    }

    $('runtimeVersion').textContent = magpie.version ? 'v' + magpie.version : '—';
    $('packageVersion').textContent = 'fnOS 包 ' + (magpie.package_version ? 'v' + magpie.package_version : '—');

    var cpu = Number(magpie.cpu_percent);
    $('cpuVal').textContent = isFinite(cpu) && magpie.cpu_percent !== null ? cpu.toFixed(1) : '—';
    $('cpuNote').textContent = '单核占用 · ' + (magpie.host_cores || '—') + ' 核主机';

    var mem = formatBytesParts(magpie.memory_rss_bytes);
    $('memVal').textContent = mem.value;
    $('memUnit').textContent = mem.unit;
    var memPercent = Number(magpie.memory_percent);
    var barWidth = isFinite(memPercent) ? Math.max(0, Math.min(100, memPercent)) : 0;
    $('memBar').style.width = barWidth.toFixed(2) + '%';
    $('memNote').textContent = 'RSS · 占主机 ' + (isFinite(memPercent) && magpie.memory_percent !== null ? memPercent.toFixed(1) + '%' : '—');

    $('uptimeMain').textContent = formatDuration(magpie.uptime_seconds);
    $('uptimeNote').textContent = magpie.started_at ? '启动于 ' + formatDateTime(magpie.started_at) : '启动时间未知';

    $('archMain').textContent = arch.host || '—';
    $('archNote').textContent = 'fpk 平台 ' + (arch.platform || '—');
    $('archElf').textContent = arch.elf_class || 'ELF';
    $('archLink').textContent = arch.static === true ? 'static' : arch.static === false ? 'dynamic' : '—';

    var port = Number(web.port) || 3430;
    var openUrl = webUrl(port);
    $('webAddr').textContent = web.addr || ('0.0.0.0:' + port);
    $('webStatusTag').textContent = web.reachable ? '可访问' : '不可访问';
    $('webStatusTag').className = web.reachable ? '' : 'warn-tag';
    $('openWebTop').href = openUrl;
    $('openWebSide').href = openUrl;

    var gatewayAddress = gateway.addr || '127.0.0.1:3425';
    state.gatewayUrl = safeUrl(gateway.url, 'http://' + gatewayAddress);
    $('gatewayAddr').textContent = gatewayAddress;
    $('gatewayStatusTag').textContent = gateway.healthy ? '仅本机' : '异常';
    $('gatewayStatusTag').className = gateway.healthy ? 'muted-tag' : 'warn-tag';

    var serviceHealth = $('serviceHealth');
    serviceHealth.className = 'live-dot' + (health === 'degraded' ? ' warn' : health === 'stopped' ? ' stopped' : '');
    $('serviceHealthText').textContent = health === 'healthy' ? '健康' : health === 'degraded' ? '异常' : '已停止';

    var declared = Array.isArray(deps.declared) ? deps.declared : [];
    $('declaredDeps').textContent = declared.length ? 'manifest · ' + declared.join(' / ') : 'manifest';
    if (bun.installed) {
      var bunText = (bun.version ? 'Bun ' + bun.version : 'Bun') + ' · ' + (bun.path || '路径未知');
      $('bunDetail').textContent = bunText;
      $('bunDetail').title = bunText;
      setDepTag($('bunTag'), '就绪', '');
    } else {
      $('bunDetail').textContent = '未找到 Bun 运行时';
      $('bunDetail').title = '';
      setDepTag($('bunTag'), '缺失', 'warn');
    }

    $('binaryDetail').textContent = binary.static === true
      ? 'Go 静态链接 · 无 libc 依赖'
      : binary.static === false
        ? '动态链接二进制'
        : '二进制信息不可用';
    setDepTag($('binaryTag'), '内置', 'neutral');

    $('dataDir').textContent = paths.data_dir || '—';
    $('logFile').textContent = paths.log_name || 'service.log';
    $('logFile').title = paths.log_file || '';

    renderUpdate(status.update);
  }

  function renderUpdate(update) {
    if (!update) {
      return;
    }
    var lastChecked = $('lastChecked');
    if (update.checked_at) {
      lastChecked.textContent = update.error
        ? '上次检查失败 · ' + formatRelative(update.checked_at)
        : '上次检查：' + formatRelative(update.checked_at);
      lastChecked.title = update.error || '';
    } else {
      lastChecked.textContent = '尚未检查';
      lastChecked.title = '';
    }

    var upstream = update.upstream || {};
    if (upstream.latest) {
      $('upstreamLatest').textContent = 'v' + upstream.latest;
      if (upstream.has_update === true) {
        setStatusTag($('upstreamTag'), '有新版', 'amber');
        $('upstreamSub').textContent = '上游最新 · 需重新打包 fpk';
      } else if (upstream.has_update === false) {
        setStatusTag($('upstreamTag'), '已是最新', 'green');
        $('upstreamSub').textContent = '上游内核最新';
      } else {
        setStatusTag($('upstreamTag'), '未知', 'slate');
        $('upstreamSub').textContent = '上游最新版本';
      }
    } else {
      $('upstreamLatest').textContent = '—';
      setStatusTag($('upstreamTag'), '未知', 'slate');
      $('upstreamSub').textContent = '未获取到上游版本';
    }
    $('upstreamLink').href = safeUrl(
      upstream.release_url,
      'https://github.com/yetone/magpie-releases/releases/latest'
    );

    var fnos = update.fnos || {};
    if (fnos.latest) {
      if (fnos.has_update === true) {
        setStatusTag($('fnosTag'), '有新版', 'amber');
        $('fnosMain').textContent = 'v' + fnos.latest;
        $('fnosSub').textContent = '发现 fnOS 应用包新版';
      } else {
        setStatusTag($('fnosTag'), '已是最新', 'green');
        $('fnosMain').textContent = '仓库同步';
        $('fnosSub').textContent = '打包仓库暂无新版';
      }
    } else {
      setStatusTag($('fnosTag'), '未知', 'slate');
      $('fnosMain').textContent = '—';
      $('fnosSub').textContent = '未获取到应用包版本';
    }
    $('fnosLink').href = safeUrl(fnos.release_url, 'https://github.com/FateLightX/magpie-fnos/releases');

    var panel = update.panel || {};
    var currentPanel = panel.current || (state.status && state.status.panel && state.status.panel.version) || '1.0.0';
    if (panel.latest) {
      if (panel.has_update === true) {
        setStatusTag($('panelTag'), '有新版', 'amber');
        $('panelMain').textContent = 'v' + panel.latest;
        $('panelSub').textContent = '发现面板新版本';
      } else {
        setStatusTag($('panelTag'), '已是最新', 'green');
        $('panelMain').textContent = '仓库同步';
        $('panelSub').textContent = '面板已是最新';
      }
    } else {
      setStatusTag($('panelTag'), '预览版', 'slate');
      $('panelMain').textContent = 'v' + currentPanel;
      $('panelSub').textContent = '独立伴生 fpk · 暂未发布';
    }
    $('panelLink').href = safeUrl(panel.release_url, 'https://github.com/FateLightX/magpie-fnos');
  }

  function maybeAutoCheck(update) {
    if (state.autoChecked) {
      return;
    }
    state.autoChecked = true;
    var checkedAt = update && update.checked_at ? Date.parse(update.checked_at) : NaN;
    if (!isFinite(checkedAt) || Date.now() - checkedAt > UPDATE_TTL_MS) {
      checkUpdates(true);
    }
  }

  async function fetchStatus(showSpin) {
    if (state.loading) {
      return;
    }
    state.loading = true;
    var refreshSvg = $('refreshBtn').querySelector('svg');
    if (showSpin && refreshSvg) {
      refreshSvg.classList.add('spin');
    }
    try {
      var response = await fetch('./api/status', {
        method: 'GET',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Accept: 'application/json' }
      });
      var payload = await response.json().catch(function () {
        return {};
      });
      if (!response.ok || !payload.ok || !payload.status) {
        var errorText = payload.error || ('HTTP ' + response.status);
        if (errorText === 'unauthorized') {
          errorText = '未授权访问';
        }
        throw new Error(errorText);
      }
      state.lastError = '';
      applyStatus(payload.status);
      maybeAutoCheck(payload.status.update);
    } catch (err) {
      var message = err && err.message ? err.message : '未知错误';
      if (message !== state.lastError) {
        state.lastError = message;
        showToast('状态读取失败：' + message);
      }
      var pill = $('statusPill');
      pill.className = 'status-pill stopped';
      $('statusText').textContent = '连接异常';
      $('heroMeta').textContent = '无法读取面板服务';
      var health = $('serviceHealth');
      health.className = 'live-dot stopped';
      $('serviceHealthText').textContent = '异常';
    } finally {
      state.loading = false;
      if (showSpin && refreshSvg) {
        setTimeout(function () {
          refreshSvg.classList.remove('spin');
        }, 450);
      }
    }
  }

  async function checkUpdates(silent) {
    if (state.checking) {
      return;
    }
    state.checking = true;
    var button = $('checkUpdateBtn');
    var label = button.querySelector('span');
    var icon = button.querySelector('svg');
    button.disabled = true;
    if (!silent) {
      label.textContent = '检查中…';
      icon.classList.add('spin');
    } else {
      $('lastChecked').textContent = '正在检查更新…';
    }
    try {
      var response = await fetch('./api/check-update', {
        method: 'POST',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-Requested-With': 'magpie-dashboard'
        },
        body: '{}'
      });
      var payload = await response.json().catch(function () {
        return {};
      });
      if (!response.ok) {
        throw new Error(payload.error || ('HTTP ' + response.status));
      }
      if (payload.update) {
        if (state.status) {
          state.status.update = payload.update;
        }
        renderUpdate(payload.update);
        if (!silent) {
          showToast(payload.update.ok ? '检查完成' : ('检查失败：' + (payload.update.error || '未知错误')));
        }
      } else if (!silent) {
        showToast('检查完成');
      }
    } catch (err) {
      if (!silent) {
        showToast('检查更新失败：' + (err && err.message ? err.message : '未知错误'));
      } else {
        $('lastChecked').textContent = '更新检查失败';
      }
    } finally {
      state.checking = false;
      button.disabled = false;
      label.textContent = '检查更新';
      icon.classList.remove('spin');
    }
  }

  function bindEvents() {
    $('refreshBtn').addEventListener('click', function () {
      fetchStatus(true);
    });
    $('checkUpdateBtn').addEventListener('click', function () {
      checkUpdates(false);
    });
    $('copyGatewayTop').addEventListener('click', function () {
      copyText(gatewayCopyUrl(), '已复制网关地址：' + gatewayCopyUrl());
    });
    $('copyGatewaySide').addEventListener('click', function () {
      copyText(gatewayCopyUrl(), '已复制网关地址：' + gatewayCopyUrl());
    });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) {
        fetchStatus(false);
      }
    });
    setInterval(function () {
      if (!document.hidden) {
        fetchStatus(false);
      }
    }, POLL_MS);
    fetchStatus(true);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindEvents);
  } else {
    bindEvents();
  }
})();
