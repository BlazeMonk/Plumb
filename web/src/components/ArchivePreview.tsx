export function ArchivePreview({ onLoad }: { onLoad: (id: string) => void }) {
  return <section className="card" aria-label="只读归档预览">
    <h2>只读归档预览</h2>
    <p>已有两个归档任务，无需创建。选择任务后点击 Load report 查看报告。</p>
    <div className="row">
      <button onClick={() => onLoad('task-1')}>加载 task-1（静态研究）</button>
      <button onClick={() => onLoad('task-2')}>加载 task-2（动态或恢复）</button>
    </div>
    <p className="subtle">此页面只查看报告和下载仿真产物，不启动研究或容器。</p>
  </section>
}
