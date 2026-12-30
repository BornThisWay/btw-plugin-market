"""Tests for the acceptance-criteria plugin and skill."""

import json
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(REPO_ROOT, "plugins", "acceptance-criteria")
SKILL_DIR = os.path.join(PLUGIN_DIR, "skills", "acceptance-criteria")


class AcceptanceCriteriaTests(unittest.TestCase):
    def test_plugin_manifest_and_marketplace_entry(self):
        with open(os.path.join(PLUGIN_DIR, ".codebuddy-plugin", "plugin.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["name"], "acceptance-criteria")
        self.assertEqual(manifest.get("skills"), "./skills")
        self.assertNotIn("version", manifest)

        with open(os.path.join(REPO_ROOT, ".codebuddy-plugin", "marketplace.json"), encoding="utf-8") as handle:
            market = json.load(handle)
        entries = {item["name"]: item for item in market["plugins"]}
        self.assertIn("acceptance-criteria", entries)
        self.assertEqual(entries["acceptance-criteria"]["source"], "./plugins/acceptance-criteria")
        self.assertTrue(entries["acceptance-criteria"].get("version"))

    def test_skill_frontmatter_and_invocability(self):
        with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertTrue(text.startswith("---\n"))
        header = text.split("---", 2)[1]
        self.assertIn("name: acceptance-criteria", header)
        self.assertIn("description:", header)
        self.assertIn("allowed-tools: Read, Glob", header)
        self.assertNotIn("AskUserQuestion", header)
        self.assertNotIn("Write", header)
        self.assertNotIn("disable-model-invocation: true", header)

    def test_skill_is_result_oriented(self):
        with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as handle:
            text = handle.read()
        for keyword in ("最终交付结果", "精确", "专业", "全面", "因任务而异", "指标诊断"):
            self.assertIn(keyword, text)
        for heavy_keyword in ("自检声明", "执行步骤", "可直接粘贴", "流程", "追问", "AskUserQuestion", "执行过程"):
            self.assertNotIn(heavy_keyword, text)

    def test_skill_referenced_files_and_template_sections(self):
        for name in ("reference.md", "templates/acceptance-template.md"):
            self.assertTrue(os.path.isfile(os.path.join(SKILL_DIR, name)), name)

        with open(os.path.join(SKILL_DIR, "templates", "acceptance-template.md"), encoding="utf-8") as handle:
            template = handle.read()
        for section in ("任务类型", "验收指标", "指标诊断", "判定规则", "待确认"):
            self.assertIn(section, template)
        for heavy_section in ("交付自检声明", "执行约束", "交付物清单"):
            self.assertNotIn(heavy_section, template)

        with open(os.path.join(SKILL_DIR, "reference.md"), encoding="utf-8") as handle:
            reference = handle.read()
        for task_type in ("文档", "代码", "数据分析", "设计", "文案", "调研", "图像", "表格", "模糊词", "优先级", "四条标准"):
            self.assertIn(task_type, reference)


if __name__ == "__main__":
    unittest.main()