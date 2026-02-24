import paramiko
import config
import os

def deploy_to_server(server_config):
    ip = server_config['ip']
    user = server_config['user']
    pwd = server_config['pwd']
    
    download_url = "http://192.168.0.5:9000/obsidian/tools_distribution/compin-tools.tar.gz"
    remote_tar = "/tmp/compin-tools.tar.gz"
    install_path = "/opt/compin-tools"
    gemini_key = os.getenv('GEMINI_API_KEY')

    print("\n🚀 正在通过 MinIO 部署到服务器: {} ...".format(ip))

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        ssh.connect(ip, username=user, password=pwd, timeout=20)
        
        # 1. 远程下载并解压项目到安装路径
        commands_initial_setup = [
            "sudo mkdir -p {}".format(install_path),
            "sudo chown {}:{} {}".format(user, user, install_path),
            "rm -f {}".format(remote_tar),
            "curl -L {} -o {}".format(download_url, remote_tar),
            "tar -xzf {} -C {}".format(remote_tar, install_path),
            "rm -f {}".format(remote_tar) # Clean up tarball
        ]

        for cmd in commands_initial_setup:
            print("   -> 执行: {}".format(cmd))
            if "sudo" in cmd:
                stdin, stdout, stderr = ssh.exec_command("sudo -S sh -c '{}'".format(cmd))
                stdin.write(pwd + "\n")
                stdin.flush()
            else:
                stdin, stdout, stderr = ssh.exec_command(cmd)
            
            exit_status = stdout.channel.recv_exit_status()
            if exit_status != 0:
                print("      ⚠️ 命令失败 (状态码 {}): {}".format(exit_status, stderr.read().decode().strip()))
                raise Exception(f"Initial setup failed on {ip}")

        # 2. 写入包装脚本并创建软链接
        print("   -> 创建全局命令包装脚本...")
        tools = {"gcp": "gcp.py", "grun": "grun.py"}
        for tool_name, script_file in tools.items():
            wrapper_script_path = os.path.join("/usr/local/bin", tool_name)
            actual_script_path = os.path.join(install_path, "tools", script_file)
            
            # NEW: Use uv run python in the wrapper script
            wrapper_content = f"""#!/bin/bash
# This wrapper activates the uv virtual environment and runs the Compin tool.

# Source the activate script to ensure the virtual environment is fully set up
source /opt/compin-tools/.venv/bin/activate

# Set PYTHONPATH to include the project root for internal module imports
# This is still important as uv run python might not set it by default in all contexts
export PYTHONPATH=\"$PYTHONPATH:/opt/compin-tools\"

# Execute the actual Python script using uv run python
/opt/compin-tools/.venv/bin/uv run python {actual_script_path} \"$@\" # Pass all arguments
"""

            # Write the wrapper script to a temporary file, then move with sudo
            remote_temp_wrapper = f"/tmp/{tool_name}_wrapper.sh"
            stdin, stdout, stderr = ssh.exec_command(f"echo \"{wrapper_content}\" > {remote_temp_wrapper}")
            exit_status = stdout.channel.recv_exit_status()
            if exit_status != 0: raise Exception(f"Failed to write temp wrapper for {tool_name}")

            # Make wrapper executable and move to /usr/local/bin
            cmd_make_exec = f"chmod +x {remote_temp_wrapper}"
            stdin, stdout, stderr = ssh.exec_command(cmd_make_exec)
            exit_status = stdout.channel.recv_exit_status()
            if exit_status != 0: raise Exception(f"Failed to make wrapper executable for {tool_name}")

            cmd_move_wrapper = f"sudo -S mv {remote_temp_wrapper} {wrapper_script_path}"
            stdin, stdout, stderr = ssh.exec_command(cmd_move_wrapper)
            stdin.write(pwd + "\n") # Provide password for sudo
            stdin.flush()
            exit_status = stdout.channel.recv_exit_status()
            if exit_status != 0:
                raise Exception(f"Failed to move wrapper for {tool_name}: {stderr.read().decode().strip()}")
            print(f"   ✅ {tool_name} 全局命令已创建。")

        # 3. 配置全局环境变量 (确保 AI 密钥在所有 shell 中可用)
        print("   -> 配置全局 GEMINI_API_KEY...")
        cmd_env = f"if ! grep -q 'GEMINI_API_KEY' /etc/environment; then echo 'GEMINI_API_KEY=\"{gemini_key}\"' | sudo -S tee -a /etc/environment; fi"
        stdin, stdout, stderr = ssh.exec_command(cmd_env)
        stdin.write(pwd + "\n") # Provide password for sudo
        stdin.flush()
        exit_status = stdout.channel.recv_exit_status()
        if exit_status != 0:
            print(f"      ⚠️ GEMINI_API_KEY 配置失败 (状态码 {exit_status}): {stderr.read().decode().strip()}")
        else:
            print("      ✅ GEMINI_API_KEY 已配置。")

        print("✅ 服务器 {} 部署成功！".format(ip))

    except Exception as e:
        print("❌ 部署到服务器 {} 失败: {}".format(ip, e))
    finally:
        ssh.close()

def main():
    if not os.getenv('GEMINI_API_KEY'):
        print("❌ 错误: 本地环境未发现 GEMINI_API_KEY。")
        return

    print("--- [Compin Tools 全集群部署程序] ---")
    for server in config.SERVERS:
        deploy_to_server(server)
    print("\n🎉 全集群部署任务全部执行完毕。")

if __name__ == "__main__":
    main()
