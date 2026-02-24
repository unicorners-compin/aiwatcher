import paramiko
import config

ollama_server_config = next((s for s in config.SERVERS if s['ip'] == '10.55.110.89'), None)

if not ollama_server_config:
    print("Error: Configuration for server 10.55.110.89 not found in config.py")
    exit(1)

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    print(f"Connecting to {ollama_server_config['ip']} to reload NVIDIA drivers...")
    ssh.connect(
        ollama_server_config['ip'],
        username=ollama_server_config['user'],
        password=ollama_server_config['pwd'],
        timeout=10
    )
    print("Connection successful. Executing driver reload command...")
    
    command = "sudo -S sh -c 'rmmod nvidia_uvm nvidia_drm nvidia_modeset nvidia && modprobe nvidia nvidia_modeset nvidia_drm nvidia_uvm'"
    stdin, stdout, stderr = ssh.exec_command(command)
    
    stdin.write(ollama_server_config['pwd'] + '\\n')
    stdin.flush()
    
    exit_status = stdout.channel.recv_exit_status()
    if exit_status == 0:
        print("Command executed successfully. NVIDIA drivers should be reloaded.")
    else:
        print(f"Command failed with exit status: {exit_status}")
        error = stderr.read().decode()
        if error:
            print("--- Stderr ---")
            print(error.strip())

except Exception as e:
    print(f"An error occurred: {e}")
finally:
    ssh.close()
    print("Connection closed.")
