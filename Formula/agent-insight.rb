class AgentInsight < Formula
  desc "AI 智能体每日交互、算力吞吐与结对习惯统计洞察系统 (Agent Insight)"
  homepage "https://github.com/yeziyu/homebrew-tap"
  url "file:///Users/yeziyu/Code/Workspace/homebrew-tap/archive/agent-insight-2.0.0.tar.gz"
  sha256 "f3c2612bab6caa4c0fc3799c28d6388aa576334f9c2b08ffc086a08a0fb58190" # 将被打包脚本自动替换为真实的 sha256
  license "MIT"

  depends_on "python@3.11"

  resources_do = proc do
    # 声明 rich 及其全套依赖，用于在完全隔离的虚拟环境中安装
    resource "mdurl" do
      url "https://files.pythonhosted.org/packages/b0/eb/c42289fca6dc2397ad5fa2f275607db296ef2c6e6eb7b02db7c276b92131/mdurl-0.1.2.tar.gz"
      sha256 "bb41dc2ee6eb214ad6f5911da4b5458b99026a7e189b9606a6d0613cb35ec14e"
    end

    resource "markdown-it-py" do
      url "https://files.pythonhosted.org/packages/08/94/a3a3036495be13cb1f0af27ec47fa41dc563b784a9ff272c4e259e86337f/markdown-it-py-3.0.0.tar.gz"
      sha256 "e6a0ee04abfe75c5cc5ece6c070441d3d63b2f6ef829f7cf53112e4f3f019018"
    end

    resource "pygments" do
      url "https://files.pythonhosted.org/packages/b9/eb/647970d4734df279b9b47e2467d58f3fb8f35c59368d18471e427fbf930f/pygments-2.18.0.tar.gz"
      sha256 "786ebb80687107eec7bcab6ab4d1561ab666014e7a8a1ecf2ab092a8afab78d1"
    end

    resource "typing-extensions" do
      url "https://files.pythonhosted.org/packages/df/db/a8c62c9540b610c85c39178229b499147164fe51a2ec9abfec176943a41c/typing_extensions-4.12.0.tar.gz"
      sha256 "8cf625cd06720f4c08404a3f12443a6d1dbb314db0b4d45543c7438db02c89f4"
    end

    resource "rich" do
      url "https://files.pythonhosted.org/packages/c8/f5/db469c470129a008c2921509930f9a263ab2dbb132800fb738d879207e4d/rich-13.7.1.tar.gz"
      sha256 "e2380f2d4e76a66a1d821434d34eb65b6db0e1ce4999f8d9b89ad4db7823528b"
    end
  end

  instance_eval(&resources_do)

  include Language::Python::Virtualenv

  def install
    # 创建虚拟环境
    venv = virtualenv_create(libexec, "python3")
    
    # 独立安装 rich 及其依赖
    resources.each do |r|
      venv.pip_install r
    end

    # 安装主脚本
    libexec.install "analyze_conversations.py"
    chmod 0755, libexec/"analyze_conversations.py"

    # 生成包装脚本，让用户直接运行 `agent-insight`
    (bin/"agent-insight").write_env_script libexec/"analyze_conversations.py", {}
  end

  test do
    system "#{bin}/agent-insight", "--help"
  end
end
