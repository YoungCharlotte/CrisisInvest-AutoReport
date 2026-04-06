from setuptools import setup, find_packages

setup(
    name="crisisinvest-autoreport",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "anthropic>=0.40.0",
        "click>=8.1.0",
        "requests>=2.31.0",
        "python-dotenv>=1.0.0",
        "rich>=13.0.0",
        "python-docx>=0.8.11",
        "pydantic>=2.0",
        "httpx>=0.24",
        "flask>=3.0.0",
        "gunicorn>=21.2.0",
    ],
    entry_points={
        "console_scripts": [
            "autoreport=src.cli:cli",
        ],
    },
)
