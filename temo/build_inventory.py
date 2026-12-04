#!/usr/bin/env python3
"""
Скрипт для распаковки архива kube_pak.zip и сборки инвентарного файла Ansible.

Структура:
  [группа]
  [:контекст]
  [:cpl]
  IP user=группа cluster=контекст
"""

import os
import sys
import zipfile
import tempfile
import yaml


def parse_kubeconfig(config_path):
    """Парсит kubeconfig и возвращает список (ip, context_name) пар."""
    with open(config_path, 'r') as f:
        data = yaml.safe_load(f)

    # Собираем mapping: cluster_name -> ip
    cluster_ips = {}
    for cluster in data.get('clusters', []):
        cluster_info = cluster.get('cluster', {})
        server = cluster_info.get('server', '')
        name = cluster.get('name', '')
        # Извлекаем IP из server (https://IP:port)
        if server:
            # Убираем протокол и порт
            ip = server.replace('https://', '').replace('http://', '').split(':')[0]
            cluster_ips[name] = ip

    # Собираем контексты
    results = []
    for ctx in data.get('contexts', []):
        ctx_info = ctx.get('context', {})
        cluster_name = ctx_info.get('cluster', '')
        context_name = ctx.get('name', '')
        ip = cluster_ips.get(cluster_name, 'UNKNOWN')
        results.append((ip, context_name))

    return results


def build_inventory(archive_path, output_path):
    """Распаковывает архив и строит инвентарный файл."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Распаковка
        with zipfile.ZipFile(archive_path, 'r') as zf:
            zf.extractall(tmpdir)

        # Ищем корневую папку (первый элемент в архиве)
        entries = os.listdir(tmpdir)
        if len(entries) == 1:
            root = os.path.join(tmpdir, entries[0])
        else:
            root = tmpdir

        # Собираем инвентарь
        lines = []
        groups = sorted(os.listdir(root))

        for group in groups:
            group_path = os.path.join(root, group)
            if not os.path.isdir(group_path):
                continue

            config_file = os.path.join(group_path, 'config')
            if not os.path.isfile(config_file):
                continue

            # Ansible INI не допускает @, . и - в именах групп
            safe_group = group.replace('@', '_').replace('.', '_').replace('-', '_')
            lines.append(f"[{safe_group}]")

            try:
                entries_list = parse_kubeconfig(config_file)
            except Exception as e:
                print(f"  WARNING: ошибка при парсинге {config_file}: {e}", file=sys.stderr)
                continue

            for ip, context_name in entries_list:
                safe_context = context_name.replace('@', '_').replace('.', '_').replace('-', '_')
                lines.append(f"[:{safe_context}]")
                lines.append("[:cpl]")
                lines.append(f"{ip} user={group} cluster={context_name}")

            lines.append("")

        # Записываем результат
        with open(output_path, 'w') as f:
            f.write('\n'.join(lines) + '\n')

    print(f"Инвентарный файл создан: {output_path}")
    print(f"Групп: {len(groups)}")


if __name__ == '__main__':
    archive = sys.argv[1] if len(sys.argv) > 1 else 'kube_pak.zip'
    output = sys.argv[2] if len(sys.argv) > 2 else 'inventory.ini'

    if not os.path.isfile(archive):
        print(f"Ошибка: архив '{archive}' не найден.", file=sys.stderr)
        sys.exit(1)

    build_inventory(archive, output)
