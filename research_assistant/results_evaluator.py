# research_assistant/results_evaluator.py
import requests
import json
import io
import os
from pathlib import Path
import config
from common import utils
from minio import Minio

STATE_FILE = Path("/home/zyren/AIprojectwatch/research_assistant/evaluations_state.json")

def load_evaluated_commits():
    """
    Loads the set of git commits that have already been evaluated from the state file.
    """
    if STATE_FILE.exists():
        with open(STATE_FILE, 'r', encoding='utf-8') as f:
            return set(json.load(f))
    return set()

def save_evaluated_commits(evaluated_commits):
    """
    Saves the set of evaluated git commits to the state file.
    """
    with open(STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(list(evaluated_commits), f, indent=4)


class ResultsEvaluator:
    def __init__(self):
        self.minio_client = Minio(
            config.MINIO_ENDPOINT.replace("http://", "").replace("https://", "").rstrip("/"),
            access_key=config.MINIO_ACCESS_KEY,
            secret_key=config.MINIO_SECRET_KEY,
            secure=config.MINIO_SECURE
        )
        self.gitea_headers = {"Authorization": f"token {config.GITEA_TOKEN}"}
        self.evaluated_commits = load_evaluated_commits()

    def get_active_repos(self):
        url = f'{config.GITEA_URL}/api/v1/orgs/{config.GITEA_OWNER}/repos'
        try:
            res = requests.get(url, headers=self.gitea_headers, timeout=10)
            return [r['name'] for r in res.json() if not r['empty']] if res.status_code == 200 else []
        except Exception as e:
            print(f"❌ Failed to get Gitea repositories: {e}")
            return []

    def get_commit_message(self, owner, repo, sha):
        url = f'{config.GITEA_URL}/api/v1/repos/{owner}/{repo}/commits/{sha}'
        try:
            res = requests.get(url, headers=self.gitea_headers, timeout=10)
            if res.status_code == 200:
                return res.json()['commit']['message'].strip()
        except Exception as e:
            print(f"❌ Failed to get commit message for {sha}: {e}")
        return "N/A"

    def evaluate_new_results(self):
        print("[*] Starting experiment results evaluation...")
        repos = self.get_active_repos()
        if not repos:
            print("No active repositories found to evaluate.")
            return

        for repo in repos:
            print(f"--- Processing repository: {repo} ---")
            try:
                # List all objects to find meta.json and results.json pairs
                objects = self.minio_client.list_objects(config.BUCKET_SIM, prefix=f"{repo}/", recursive=True)
                
                repo_commits_to_evaluate = []
                for obj in objects:
                    if obj.object_name.endswith("meta.json"):
                        meta_data = self.minio_client.get_object(config.BUCKET_SIM, obj.object_name).read().decode('utf-8')
                        meta = json.loads(meta_data)
                        git_commit = str(meta.get("git_commit", ""))[:7].lower() # Use short SHA
                        
                        if git_commit and git_commit not in self.evaluated_commits:
                            # Found a new commit with meta.json
                            results_json_path = obj.object_name.replace("meta.json", "results.json")
                            try:
                                # Check if corresponding results.json exists
                                self.minio_client.stat_object(config.BUCKET_SIM, results_json_path)
                                repo_commits_to_evaluate.append({
                                    "commit": git_commit,
                                    "meta_path": obj.object_name,
                                    "results_path": results_json_path
                                })
                            except Exception: # results.json not found
                                pass

                if not repo_commits_to_evaluate:
                    print(f"No new experiment results found for {repo}.")
                    continue
                
                for eval_item in repo_commits_to_evaluate:
                    commit = eval_item['commit']
                    results_path = eval_item['results_path']
                    print(f"Analyzing new results for commit: {commit} in {repo}...")
                    
                    results_data = self.minio_client.get_object(config.BUCKET_SIM, results_path).read().decode('utf-8')
                    commit_message = self.get_commit_message(config.GITEA_OWNER, repo, commit)
                    
                    prompt = f"""
                    你是一位经验丰富的数据科学家，正在评估一次新的实验结果。请根据以下信息，用中文提供一份详细的评估报告：

                    仓库: {repo}
                    Git 提交哈希: {commit}
                    提交信息: {commit_message}
                    实验结果 (results.json): {results_data}

                    请评估以下几点：
                    1.  **结果解读**: 这些实验结果意味着什么？是否有关键指标的提升或下降？
                    2.  **代码影响分析**: 结合提交信息，分析本次代码变更可能对实验结果产生了什么具体影响？
                    3.  **发现与问题**: 这次实验暴露了哪些新的问题、意外发现或值得进一步探索的方向？
                    4.  **下一步建议**: 基于当前结果，对后续的实验或代码迭代有什么具体的建议？
                    """
                    
                    ai_evaluation = utils.call_ai_model(prompt)
                    
                    if ai_evaluation:
                        print("\n--- 🤖 AI Experiment Evaluation for {} ({}) 🤖 ---".format(repo, commit))
                        print(ai_evaluation)
                        print("--------------------------------------------------\n")
                        
                        # Upload evaluation to MinIO
                        try:
                            eval_filename = f"Evaluation-{repo}-{commit}.md"
                            eval_data = ai_evaluation.encode('utf-8')
                            self.minio_client.put_object(
                                config.BUCKET_REPORT,
                                f"experiments/{eval_filename}",
                                io.BytesIO(eval_data),
                                len(eval_data),
                                content_type='text/markdown; charset=utf-8'
                            )
                            print(f"✅ Evaluation uploaded to MinIO: {config.BUCKET_REPORT}/experiments/{eval_filename}")
                        except Exception as e:
                            print(f"❌ Failed to upload evaluation to MinIO: {e}")

                        self.evaluated_commits.add(commit)
                        # Here, we could also integrate this into a daily audit report or send email
                    else:
                        print(f"AI failed to generate evaluation for {commit} in {repo}.")

            except Exception as e:
                print(f"❌ Error processing {repo}: {e}")
        
        save_evaluated_commits(self.evaluated_commits)
        print("[*] Experiment results evaluation completed.")

def run_results_evaluator():
    evaluator = ResultsEvaluator()
    evaluator.evaluate_new_results()

if __name__ == "__main__":
    run_results_evaluator()
