const chartData = JSON.parse(document.getElementById('chart-data').textContent);
const categories = Object.entries(chartData.categories);
const statuses = Object.entries(chartData.statuses);
const colors = {
  Open: '#71879b',
  Assigned: '#587da3',
  'In Progress': '#32638b',
  Overdue: '#b85b50',
  Escalated: '#c18d38',
  Resolved: '#54846a'
};
const categoryPalette = ['#426b9b', '#69839a', '#43877f', '#a77c32', '#5b9072'];
const animation = false;
const tooltip = {
  backgroundColor: '#172b46', titleFont: { family: 'Inter', weight: '600' },
  bodyFont: { family: 'Inter' }, padding: 10, cornerRadius: 7
};
function wrapCategory(name) {
  if (name.length <= 18) return name;
  const words = name.split(' ');
  let first = '';
  while (words.length && (first + ' ' + words[0]).trim().length <= 18) {
    first = (first + ' ' + words.shift()).trim();
  }
  return first ? [first, words.join(' ')] : name;
}
Chart.defaults.font.family = 'Inter, "Segoe UI", sans-serif';
Chart.defaults.color = '#52637a';

new Chart(document.getElementById('category-chart'), {
  type: 'bar',
  data: {
    labels: categories.map(([name]) => wrapCategory(name)),
    datasets: [{ data: categories.map(([, count]) => count), backgroundColor: categories.map((_, index) => categoryPalette[index % categoryPalette.length]), borderRadius: 5, maxBarThickness: 24 }]
  },
  options: {
    indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation,
    plugins: { legend: { display: false }, tooltip },
    scales: { x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: '#e3e8ec' } }, y: { grid: { display: false } } }
  }
});

new Chart(document.getElementById('status-chart'), {
  type: 'doughnut',
  data: {
    labels: statuses.map(([name]) => name),
    datasets: [{ data: statuses.map(([, count]) => count), backgroundColor: statuses.map(([name]) => colors[name] || '#71879b'), borderWidth: 2 }]
  },
  options: { responsive: true, maintainAspectRatio: false, animation, cutout: '66%', plugins: { tooltip, legend: { position: 'right', labels: { boxWidth: 11, padding: 12, usePointStyle: true, pointStyle: 'rectRounded' } } } }
});
