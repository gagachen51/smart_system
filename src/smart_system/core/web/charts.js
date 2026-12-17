/* Generic dependency-free SVG chart helpers. */
(function (root) {
  'use strict';

  const SE = root.SEApp = root.SEApp || {};
  const charts = SE.charts = SE.charts || {};
  const esc = (SE.core && SE.core.esc) || function (value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  };

  function number(value, fallback) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
  }

  charts.trendChart = function (points, options) {
    const opts = options || {};
    const data = Array.isArray(points) ? points : [];
    const width = number(opts.width, 480);
    const height = number(opts.height, 160);
    const pad = number(opts.padding, 24);
    const values = data.map(function (item) { return number(item.value, 0); });
    const max = Math.max(number(opts.max, 0), Math.max.apply(null, values.concat([1])));
    const innerW = Math.max(1, width - pad * 2);
    const innerH = Math.max(1, height - pad * 2);
    const step = data.length > 1 ? innerW / (data.length - 1) : 0;
    const coords = data.map(function (item, index) {
      const x = pad + (data.length > 1 ? step * index : innerW / 2);
      const y = height - pad - (number(item.value, 0) / max) * innerH;
      return { x: Number(x.toFixed(1)), y: Number(y.toFixed(1)), label: item.label, value: item.value };
    });
    const line = coords.map(function (point) { return point.x + ',' + point.y; }).join(' ');
    const dots = coords.map(function (point) {
      return '<circle cx="' + point.x + '" cy="' + point.y + '" r="3"><title>' +
        esc(point.label) + ': ' + esc(point.value) + '</title></circle>';
    }).join('');
    const labels = coords.length ? (
      '<text x="' + coords[0].x + '" y="' + (height - 6) + '">' + esc(coords[0].label) + '</text>' +
      '<text x="' + coords[coords.length - 1].x + '" y="' + (height - 6) + '" text-anchor="end">' +
      esc(coords[coords.length - 1].label) + '</text>'
    ) : '';
    return '<svg class="chart chart-trend" viewBox="0 0 ' + width + ' ' + height +
      '" role="img" aria-label="' + esc(opts.label || 'Trend chart') + '">' +
      '<line x1="' + pad + '" y1="' + (height - pad) + '" x2="' + (width - pad) + '" y2="' +
      (height - pad) + '" class="chart-axis"/>' +
      (line ? '<polyline points="' + line + '" class="chart-line"/>' : '') +
      dots + labels + '</svg>';
  };

  charts.barChart = function (items, options) {
    const opts = options || {};
    const data = Array.isArray(items) ? items : [];
    const width = number(opts.width, 480);
    const height = number(opts.height, 180);
    const pad = number(opts.padding, 24);
    const values = data.map(function (item) { return number(item.value, 0); });
    const max = Math.max(number(opts.max, 0), Math.max.apply(null, values.concat([1])));
    const innerW = Math.max(1, width - pad * 2);
    const innerH = Math.max(1, height - pad * 2);
    const slot = data.length ? innerW / data.length : innerW;
    const barWidth = Math.max(2, slot * 0.62);
    const bars = data.map(function (item, index) {
      const value = number(item.value, 0);
      const barHeight = (value / max) * innerH;
      const x = pad + slot * index + (slot - barWidth) / 2;
      const y = height - pad - barHeight;
      return '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' +
        barWidth.toFixed(1) + '" height="' + Math.max(0, barHeight).toFixed(1) + '">' +
        '<title>' + esc(item.label) + ': ' + esc(value) + '</title></rect>';
    }).join('');
    return '<svg class="chart chart-bar" viewBox="0 0 ' + width + ' ' + height +
      '" role="img" aria-label="' + esc(opts.label || 'Bar chart') + '">' +
      '<line x1="' + pad + '" y1="' + (height - pad) + '" x2="' + (width - pad) + '" y2="' +
      (height - pad) + '" class="chart-axis"/>' + bars + '</svg>';
  };

  charts.ringChart = function (value, options) {
    const opts = options || {};
    const size = number(opts.size, 96);
    const stroke = number(opts.stroke, 10);
    const maximum = Math.max(1, number(opts.max, 100));
    const ratio = Math.max(0, Math.min(1, number(value, 0) / maximum));
    const radius = (size - stroke) / 2;
    const circumference = 2 * Math.PI * radius;
    const dash = circumference * ratio;
    const label = opts.label ? '<text x="' + (size / 2) + '" y="' + (size / 2 + 4) +
      '" text-anchor="middle" class="chart-label">' + esc(opts.label) + '</text>' : '';
    return '<svg class="chart chart-ring" viewBox="0 0 ' + size + ' ' + size +
      '" role="img" aria-label="' + esc(opts.ariaLabel || 'Ring chart') + '">' +
      '<circle cx="' + (size / 2) + '" cy="' + (size / 2) + '" r="' + radius +
      '" fill="none" stroke-width="' + stroke + '" class="chart-track"/>' +
      '<circle cx="' + (size / 2) + '" cy="' + (size / 2) + '" r="' + radius +
      '" fill="none" stroke-width="' + stroke + '" class="chart-value" ' +
      'stroke-dasharray="' + dash.toFixed(1) + ' ' + circumference.toFixed(1) + '" ' +
      'stroke-linecap="round" transform="rotate(-90 ' + (size / 2) + ' ' + (size / 2) + ')"/>' +
      label + '</svg>';
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
