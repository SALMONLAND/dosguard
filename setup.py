from setuptools import setup, find_packages

setup(
    name="dosguard",
    version="0.1.0",
    description="Flask를 위한 경량 DoS 방어 미들웨어 (슬라이딩 윈도우)",
    author="이동혁",
    packages=find_packages(),
    install_requires=["flask>=2.0"],
    python_requires=">=3.8",
)
