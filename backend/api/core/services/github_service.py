"""
GitHub API service for fetching repository contents and metadata.
"""

import httpx
import base64
import json
from typing import Optional, Dict, Any, List


class GitHubService:
    """Service for interacting with GitHub API"""
    
    BASE_URL = "https://api.github.com"
    
    def __init__(self, token: Optional[str] = None):
        self.token = token
        self.headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "OpSynth-DevOps-Platform"
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
    
    async def fetch_file_content(
        self, 
        owner: str, 
        repo: str, 
        path: str,
        branch: str = "main"
    ) -> Optional[str]:
        """
        Fetch a single file's content from repository.
        
        Args:
            owner: Repository owner
            repo: Repository name
            path: File path in repository
            branch: Branch name (default: main)
            
        Returns:
            Decoded file content as string, or None if not found
        """
        url = f"{self.BASE_URL}/repos/{owner}/{repo}/contents/{path}"
        params = {"ref": branch}
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=self.headers, params=params)
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get("content"):
                        # Decode base64 content
                        decoded = base64.b64decode(data["content"]).decode('utf-8')
                        return decoded
                elif response.status_code == 404:
                    return None
                else:
                    print(f"GitHub API error fetching {path}: {response.status_code}")
                    return None
        except Exception as e:
            print(f"Error fetching file {path}: {str(e)}")
            return None
    
    async def fetch_directory_contents(
        self,
        owner: str,
        repo: str,
        path: str = "",
        branch: str = "main"
    ) -> List[Dict[str, Any]]:
        """
        Fetch directory contents from repository.
        
        Returns:
            List of file/directory metadata
        """
        url = f"{self.BASE_URL}/repos/{owner}/{repo}/contents/{path}"
        params = {"ref": branch}
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=self.headers, params=params)
                
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"GitHub API error fetching directory: {response.status_code}")
                    return []
        except Exception as e:
            print(f"Error fetching directory: {str(e)}")
            return []
    
    async def get_repository_info(self, owner: str, repo: str) -> Optional[Dict[str, Any]]:
        """Get repository metadata"""
        url = f"{self.BASE_URL}/repos/{owner}/{repo}"
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=self.headers)
                
                if response.status_code == 200:
                    return response.json()
                else:
                    return None
        except Exception as e:
            print(f"Error fetching repo info: {str(e)}")
            return None
    
    async def get_default_branch(self, owner: str, repo: str) -> str:
        """Get repository's default branch"""
        repo_info = await self.get_repository_info(owner, repo)
        return repo_info.get("default_branch", "main") if repo_info else "main"

    async def fetch_repository_tree(
        self,
        owner: str,
        repo: str,
        ref: str = "main",
        recursive: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Fetch repository tree entries using GitHub's git/trees API.

        Args:
            owner: Repository owner
            repo: Repository name
            ref: Branch, tag, or commit SHA
            recursive: Whether to fetch recursively

        Returns:
            List of tree entries with fields like path/type/size
        """
        recursive_param = "1" if recursive else "0"
        url = f"{self.BASE_URL}/repos/{owner}/{repo}/git/trees/{ref}"
        params = {"recursive": recursive_param}

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=self.headers, params=params)
                if response.status_code == 200:
                    data = response.json()
                    return data.get("tree", []) or []

                # Fallback: resolve branch to default when ref lookup fails.
                if response.status_code == 404 and ref != "main":
                    fallback_url = f"{self.BASE_URL}/repos/{owner}/{repo}/git/trees/main"
                    fallback = await client.get(fallback_url, headers=self.headers, params=params)
                    if fallback.status_code == 200:
                        data = fallback.json()
                        return data.get("tree", []) or []

                print(f"GitHub API error fetching tree: {response.status_code}")
                return []
        except Exception as e:
            print(f"Error fetching repository tree: {str(e)}")
            return []
    
    async def list_branches(self, owner: str, repo: str) -> List[str]:
        """List all branches in repository"""
        url = f"{self.BASE_URL}/repos/{owner}/{repo}/branches"
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=self.headers)
                
                if response.status_code == 200:
                    branches = response.json()
                    return [branch["name"] for branch in branches]
                else:
                    return []
        except Exception as e:
            print(f"Error listing branches: {str(e)}")
            return []


async def get_github_service(token: Optional[str] = None) -> GitHubService:
    """Factory function to create GitHub service instance"""
    return GitHubService(token)
