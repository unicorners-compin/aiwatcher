import paramiko
import sys

server_ip = '192.168.0.52'
admin_user = 'admin'
admin_pwd = 'admin' # Temporary hardcoded password

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    print(f'Connecting to {server_ip} as {admin_user} to modify sudoers...')
    ssh.connect(server_ip, username=admin_user, password=admin_pwd, timeout=15)
    print('Connection successful.')

    # Backup sudoers file (using the password if needed)
    print('-> Backing up /etc/sudoers...')
    # Try using admin_pwd with sudo -S, if it works, good. Otherwise, just execute as root.
    cmd_backup = f'cp /etc/sudoers /etc/sudoers.bak'
    stdin, stdout, stderr = ssh.exec_command(cmd_backup)
    exit_status = stdout.channel.recv_exit_status()
    if exit_status != 0: print(f'   ⚠️ Backup failed (status {exit_status}): {stderr.read().decode().strip()}')
    else: print('   ✅ Backup created.')

    # Add zyren to sudo group directly (as admin is root)
    print('-> Adding zyren to sudo group...')
    cmd_add_group = f'usermod -aG sudo zyren'
    stdin, stdout, stderr = ssh.exec_command(cmd_add_group)
    exit_status = stdout.channel.recv_exit_status()
    if exit_status != 0:
        # Try wheel group if sudo group doesn't exist
        if "group 'sudo' does not exist" in stderr.read().decode():
            print("   sudo group not found, trying wheel group...")
            cmd_add_group = f'usermod -aG wheel zyren'
            stdin, stdout, stderr = ssh.exec_command(cmd_add_group)
            exit_status = stdout.channel.recv_exit_status()
            if exit_status != 0: print(f'   ⚠️ Failed to add zyren to wheel group (status {exit_status}): {stderr.read().decode().strip()}')
            else: print('   ✅ zyren added to wheel group.')
        else:
            print(f'⚠️ Failed to add zyren to sudo group (status {exit_status}): {stderr.read().decode().strip()}')
    else:
        print('   ✅ zyren added to sudo group.')

    # Create /etc/sudoers.d/zyren_sudo file
    sudo_config_content = "zyren ALL=(ALL) NOPASSWD: ALL"
    sudoers_d_file = "/etc/sudoers.d/zyren_sudo"
    print(f'-> Creating {sudoers_d_file}...')
    # Use a direct echo to file, which works as admin is root
    cmd_write_sudoers = f"echo '{sudo_config_content}' > {sudoers_d_file}"
    stdin, stdout, stderr = ssh.exec_command(cmd_write_sudoers)
    exit_status = stdout.channel.recv_exit_status()
    if exit_status != 0:
        print(f'⚠️ Failed to write to {sudoers_d_file} (status {exit_status}): {stderr.read().decode().strip()}')
    else:
        print(f'✅ {sudoers_d_file} created successfully.')

    print('请提醒用户 zyren 重新登录以使 sudo 权限生效。')

except Exception as e:
    print(f'❌ Failed to connect or execute on {server_ip}: {e}')
finally:
    ssh.close()
    print('Connection closed.')
