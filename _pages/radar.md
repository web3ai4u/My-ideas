---
layout: page
permalink: /radar/
title: GitHub radar
description: Перспективные практичные репозитории со всего GitHub — тот же фильтр, что в Github_repo_news.
nav: false
nav_order: 5
---

Лента **не только моих** репозиториев. Ежедневно workflow подтягивает активные practical-проекты
(AI, agents, CLI, devops, MCP, self-hosted и т.д.), отсекает awesome-list / tutorial шум и
публикует срез здесь + в [News]({{ '/news/' | relative_url }}).

Источник логики: [web3ai4u/Github_repo_news](https://github.com/web3ai4u/Github_repo_news) (Telegram-дайджест).
Сайт — публичный журнал; Telegram-бот — доставка в чаты.

{% if site.data.github_radar %}

<p class="text-muted">
  Обновлено: <code>{{ site.data.github_radar.generated_at }}</code>
  · топ {{ site.data.github_radar.repos | size }}
</p>

<div class="table-responsive">
<table class="table">
  <thead>
    <tr>
      <th>Репозиторий</th>
      <th>★</th>
      <th>Язык</th>
      <th>Зачем смотреть</th>
    </tr>
  </thead>
  <tbody>
  {% for r in site.data.github_radar.repos %}
    <tr>
      <td><a href="{{ r.url }}" target="_blank" rel="noopener">{{ r.full_name }}</a></td>
      <td>{{ r.stars }}</td>
      <td>{{ r.language }}</td>
      <td>{{ r.pain_hint }}</td>
    </tr>
  {% endfor %}
  </tbody>
</table>
</div>
{% else %}
<p>Пока нет данных радара. Дождитесь ежедневного workflow <code>Sync repo journal</code> или запустите его вручную в Actions.</p>
{% endif %}
