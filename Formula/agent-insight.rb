class AgentInsight < Formula
  desc "AI 智能体每日交互、算力吞吐与结对习惯统计洞察系统 (Agent Insight)"
  homepage "https://github.com/yeziyu/homebrew-tap"
  url "https://github.com/dj20067/homebrew-tap/releases/download/v2.0.0/agent-insight-2.0.0.tar.gz"
  sha256 "c09c5fc924841dcfaba258572b6ffaafdd5f06c958b6972e6a403b61ecc5e423"
  license "MIT"

  depends_on "python@3.11"

  resources_do = proc do
    resource "mdurl" do
      url "https://files.pythonhosted.org/packages/d6/54/cfe61301667036ec958cb99bd3efefba235e65cdeb9c84d24a8293ba1d90/mdurl-0.1.2.tar.gz"
      sha256 "bb413d29f5eea38f31dd4754dd7377d4465116fb207585f97bf925588687c1ba"
    end

    resource "markdown-it-py" do
      url "https://files.pythonhosted.org/packages/38/71/3b932df36c1a044d397a1f92d1cf91ee0a503d91e470cbd670aa66b07ed0/markdown-it-py-3.0.0.tar.gz"
      sha256 "e3f60a94fa066dc52ec76661e37c851cb232d92f9886b15cb560aaada2df8feb"
    end

    resource "pygments" do
      url "https://files.pythonhosted.org/packages/8e/62/8336eff65bcbc8e4cb5d05b55faf041285951b6e80f33e2bff2024788f31/pygments-2.18.0.tar.gz"
      sha256 "786ff802f32e91311bff3889f6e9a86e81505fe99f2735bb6d60ae0c5004f199"
    end

    resource "typing-extensions" do
      url "https://files.pythonhosted.org/packages/ce/6a/aa0a40b0889ec2eb81a02ee0daa6a34c6697a605cf62e6e857eead9e4f85/typing_extensions-4.12.0.tar.gz"
      sha256 "8cbcdc8606ebcb0d95453ad7dc5065e6237b6aa230a31e81d0f440c30fed5fd8"
    end

    resource "rich" do
      url "https://files.pythonhosted.org/packages/b3/01/c954e134dc440ab5f96952fe52b4fdc64225530320a910473c1fe270d9aa/rich-13.7.1.tar.gz"
      sha256 "9be308cb1fe2f1f57d67ce99e95af38a1e2bc71ad9813b0e247cf7ffbcc3a432"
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
