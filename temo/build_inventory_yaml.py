#!/usr/bin/env python3
import os
import sys
import zipfile
import tempfile
import yaml


def sanitize(name):
    return name.replace('@', '_').replace('.', '_').replace('-', '_')


def parse_kubeconfig(config_path):
    with open(config_path, 'r') as f:
        data = yaml.safe_load(f)

    cluster_ips = {}
    for cluster in data.get('clusters', []):
        cluster_info = cluster.get('cluster', {})
        server = cluster_info.get('server', '')
        name = cluster.get('name', '')
        if server:
            ip = server.replace('https://', '').replace('http://', '').split(':')[0]
            cluster_ips[name] = ip

    results = []
    for ctx in data.get('contexts', []):
        ctx_info = ctx.get('context', {})
        cluster_name = ctx_info.get('cluster', '')
        context_name = ctx.get('name', '')
        ip = cluster_ips.get(cluster_name, 'UNKNOWN')
        results.append((ip, context_name))

    return results


def build_inventory(archive_path, output_path):
    with tempfile.TemporaryDirectory() as tmpdir:
        with zipfile.ZipFile(archive_path, 'r') as zf:
            zf.extractall(tmpdir)

        entries = os.listdir(tmpdir)
        if len(entries) == 1:
            root = os.path.join(tmpdir, entries[0])
        else:
            root = tmpdir

        all_children = {}
        groups = sorted(os.listdir(root))

        for group in groups:
            group_path = os.path.join(root, group)
            if not os.path.isdir(group_path):
                continue

            config_file = os.path.join(group_path, 'config')
            if not os.path.isfile(config_file):
                continue

            safe_group = sanitize(group)

            try:
                entries_list = parse_kubeconfig(config_file)
            except Exception as e:
                print("  WARNING: " + str(e), file=sys.stderr)
                continue

            context_hosts = {}
            for ip, context_name in entries_list:
                user_part = context_name.split('@')[0]
                safe_context = sanitize(user_part)

                if safe_context not in context_hosts:
                    context_hosts[safe_context] = {}

                ip_safe = ip.replace('.', '_')
                host_name = safe_group + "_" + safe_context + "_" + ip_safe
                context_hosts[safe_context][host_name] = {
                    'ansible_host': ip,
                    'ansible_user': group,
                    'cluster': context_name,
                }

            if context_hosts:
                group_children = {}
                for ctx, hosts in context_hosts.items():
                    ctx_group_name = safe_group + "_" + ctx
                    cpl_group_name = safe_group + "_" + ctx + "_cpl"
                    group_children[ctx_group_name] = {
                        'children': {
                            cpl_group_name: {
                                'hosts': hosts
                            }
                        }
                    }

                all_children[safe_group] = {'children': group_children}

        inventory = {'all': {'children': all_children}}

        with open(output_path, 'w') as f:
            yaml.dump(inventory, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    print("Inventory created: " + output_path)
    print("Groups: " + str(len(groups)))


if __name__ == '__main__':
    archive = sys.argv[1] if len(sys.argv) > 1 else 'kube_pak.zip'
    output = sys.argv[2] if len(sys.argv) > 2 else 'inventory.yml'

    if not os.path.isfile(archive):
        print("Error: archive not found: " + archive, file=sys.stderr)
        sys.exit(1)

    build_inventory(archive, output)
