"""Product planning and local visual evidence in the native Windows interface."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QComboBox, QLineEdit, QLabel, QFormLayout,
                               QPlainTextEdit, QScrollArea, QTabWidget, QWidget, QPushButton, QCheckBox,
                               QDoubleSpinBox)
from review_flow import GOALS
from product_review import review_script, read_product
from icons import icon


def _label(value, heading=False):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    w.setTextInteractionFlags(Qt.TextSelectableByMouse)
    w.setObjectName('subheading' if heading else 'muted')
    w.setText(value)
    return w


def _action(name, text, symbol, fn, primary=False):
    w = QPushButton(text)
    w.setObjectName(name)
    w.setProperty('primary', primary)
    w.setIcon(icon(symbol, '#ffffff' if primary else '#215d87'))
    w.clicked.connect(fn)
    return w


def goal_control():
    widget = QComboBox()
    for key, name in GOALS.items():
        widget.addItem(name, key)
    widget.setToolTip('Tự chọn sẽ gợi ý lời mới khi nhận ra sản phẩm và lời nguồn bị lệch hoặc trống. Chọn Giữ ý lời nguồn để chỉ dịch.')
    return widget


def _channels(channels, initial=None, optional=True):
    box = QComboBox()
    if optional:
        box.addItem('Chọn lúc xuất', '')
    for ch in channels:
        box.addItem(ch['name'], ch['id'])
    box.setCurrentIndex(max(0, box.findData(initial)))
    return box


class ProductFields:
    def __init__(self, layout, options):
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setObjectName('productName')
        self.name.setMaxLength(240)
        self.name.setText(options.get('product_name', ''))
        self.name.setPlaceholderText('Để trống để đọc tệp JSON cùng tên của từng video')
        self.facts = QLineEdit()
        self.facts.setObjectName('productFacts')
        self.facts.setMaxLength(1000)
        self.facts.setText(options.get('product_facts', ''))
        self.facts.setPlaceholderText('Ví dụ, miếng dán dành cho bản lề. Ghi chú chỉ lưu trên máy.')
        form.addRow('Tên sản phẩm', self.name)
        form.addRow('Đã kiểm chứng', self.facts)
        layout.addLayout(form)
        self.form = form

    def values(self):
        return {'product_name': self.name.text().strip(), 'product_facts': self.facts.text().strip()}


class PlanDialog(QDialog):
    """One optional manual product per selection, otherwise resolve each JSON independently."""
    def __init__(self, owner, count, pair=False):
        super().__init__(owner)
        self.setObjectName('pairPlanDialog' if pair else 'productPlanDialog')
        self.setWindowTitle('Dựng cho hai kênh' if pair else 'Sản phẩm và kịch bản')
        self.resize(620, 375)
        layout = QVBoxLayout(self)
        layout.setSpacing(13)
        layout.addWidget(_label(f'{count} nguồn  ·  {count*2} bản xem trước' if pair else 'Cấu hình cho lượt tự động dựng tiếp theo', True))
        if pair:
            self.a, self.b = (_channels(owner.channels, optional=False) for _ in range(2))
            self.b.setCurrentIndex(1 if len(owner.channels) > 1 else -1)
            form = QFormLayout()
            form.addRow('Hướng dẫn chọn mua', self.a)
            form.addRow('Kiểm tra thực tế', self.b)
            layout.addLayout(form)
        else:
            self.goal = goal_control()
            self.goal.setCurrentIndex(self.goal.findData(owner.library_goal.currentData()))
            layout.addWidget(self.goal)
        self.fields = ProductFields(layout, owner.product_defaults)
        layout.addWidget(_label('Tên nhập tay áp dụng cho tất cả video đã chọn. Nếu mỗi video giới thiệu một sản phẩm riêng, để trống cả hai ô.'))
        layout.addWidget(_label('Cùng nguồn có thể lặp cảnh. Duyệt từng kịch bản, chỉ mô tả những gì có thể kiểm chứng. Giọng Filipino dùng Google online với văn bản.' if pair else
                                'Bấm Lưu rồi chọn video và bấm Tự động dựng. Cấu hình nhập tay được xóa sau khi xếp hàng để tránh nhầm sản phẩm cho lượt sau.'))
        self.error = _label('')
        self.error.setStyleSheet('color:#a44327')
        layout.addWidget(self.error)
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(_action('cancelPlan', 'Hủy', 'close', self.reject))
        self.submit = _action('confirmPlan', 'Dựng hai bản mỗi video' if pair else 'Lưu', 'video' if pair else 'edit', self.validate, True)
        row.addWidget(self.submit)
        layout.addLayout(row)
        self.pair = pair

    def validate(self):
        values = self.fields.values()
        if self.pair and (not self.b.currentData() or self.a.currentData() == self.b.currentData()):
            self.error.setText('Chọn hai kênh khác nhau.')
            return
        if values['product_facts'] and not values['product_name']:
            self.error.setText('Nhập tên sản phẩm cho thông tin đã kiểm chứng.')
            return
        if values['product_name']:
            try:
                read_product('', values)
            except ValueError as exc:
                self.error.setText(str(exc))
                return
        self.accept()


class ReviewDialog(QDialog):
    def __init__(self, owner, draft):
        super().__init__(owner)
        self.setWindowTitle('Duyệt sản phẩm, cảnh quay và lời đọc')
        self.setObjectName('productReviewDialog')
        self.resize(806, min(690, max(550, self.screen().availableGeometry().height() - 85)))
        self.draft = draft
        self.request = None
        self.review = r = draft.get('review', {})
        self.options = opts = draft.get('options', {})
        self.market = draft.get('market', 'vn')
        self.product = product = r.get('product', {})
        top = QVBoxLayout(self)
        top.setContentsMargins(20,16,20,16)
        top.setSpacing(10)
        title = _label((draft.get('channel_name') or 'Bản xem trước') + '  /  ' + GOALS.get(r.get('goal','smart'), 'Tự chọn'), True)
        top.addWidget(title)
        top.addWidget(_label(product.get('name') or 'Chưa có tên sản phẩm. Mở mục Kịch bản để nhập.'))
        self.tabs = QTabWidget()
        self.tabs.setObjectName('reviewTabs')
        top.addWidget(self.tabs, 1)
        details = self.tab('Kiểm tra', 'search')
        summary = _label(r.get('summary') or 'Bản cũ chưa có kết quả. Chọn Dựng lại để kiểm tra.', True)
        summary.setStyleSheet('background:#fff0db;color:#854414;border-radius:6px;padding:10px' if r.get('issues') else 'background:#dcf2ee;color:#155c57;border-radius:6px;padding:10px')
        details.addWidget(summary)
        vis = r.get('vision', {})
        shots = r.get('source_visual', {})
        output = r.get('output_visual', {})
        self.block(details, 'Hình ảnh ước tính trên toàn bộ nguồn', (', '.join(vis.get('labels',[])) or 'Chưa nhận rõ nhóm vật thể') +
                   f"  ·  {len(shots.get('scenes', []))} cảnh ước tính  ·  {vis.get('samples',0)} ảnh nhận diện\n" +
                   '\n'.join(vis.get('warnings', [])))
        self.block(details, 'Lời nguồn và lời đang phát', 'Nguồn  ·  ' + r.get('source_check',{}).get('reason','Chưa kiểm tra') +
                   '\nBản dựng  ·  ' + r.get('output_check',{}).get('reason','Chưa kiểm tra'))
        if r.get('history', {}).get('matches'):
            hit = r['history']['matches'][0]
            self.block(details, 'Cảnh đã dùng', hit['channel'] + '  ·  ' + hit['basis'] + '. Mở Lịch sử để xem thêm.')
        self.block(details, 'Cảnh cần đối chiếu', '\n'.join('•  '+q for q in r.get('source_check',{}).get('shot_list',[])) or 'Kiểm tra sản phẩm, phân loại và thông tin thực tế.')
        step = f"Nguồn {draft.get('source_duration',0):.2f} giây  ·  Bản dựng {draft.get('output_duration',0):.2f} giây  ·  Thẻ lời {draft.get('card_seconds',0):.2f} giây"
        self.block(details, 'Thời lượng và chuyển động', step + f"\nĐoạn gần đứng hình dài nhất trong bản dựng khoảng {output.get('freeze_seconds', 0):.1f} giây, từ giây {output.get('freeze_start',0):.1f}." if output.get('freeze_seconds',0) else step)
        details.addStretch()
        for name, visual in [('Ảnh nguồn', shots), ('Ảnh dựng', output)]:
            page = self.tab(name, 'video')
            path = visual.get('contact_sheet', '')
            pic = QPixmap(path) if path and Path(path).is_file() else QPixmap()
            if pic.isNull():
                page.addWidget(_label('Chưa có bảng ảnh. Dựng lại video để tạo bảng ảnh.'))
            else:
                image = QLabel()
                image.setPixmap(pic.scaledToWidth(692, Qt.SmoothTransformation))
                image.setAlignment(Qt.AlignCenter)
                page.addWidget(image)
                page.addWidget(_label('Lấy mẫu theo thời gian. Mở trình phát để xem chính xác từng chuyển cảnh.'))
                page.addWidget(_action('openSheet', 'Mở ảnh đầy đủ', 'folder', lambda checked=False, p=path: owner.controller.open_path(p)))
            page.addStretch()
        script = self.tab('Kịch bản', 'edit')
        self.fields = ProductFields(script,opts)
        if product.get('origin') == 'sidecar':
            self.fields.name.setPlaceholderText('Tự đọc từ JSON · ' + product['name'][:62])
        self.goal = goal_control()
        self.goal.setObjectName('reviewGoal')
        self.goal.setCurrentIndex(max(0,self.goal.findData(opts.get('channel_goal','smart'))))
        self.target = _channels(owner.channels, draft.get('target_channel_id') or '')
        self.fields.form.addRow('Mục đích', self.goal)
        self.fields.form.addRow('Kênh nhận bản xuất', self.target)
        self.policy = owner._duration_control('product')
        self.policy.setCurrentIndex(max(0,self.policy.findData(opts.get('duration_policy','keep'))))
        self.fields.form.addRow('Nếu lời dài',self.policy)
        self.trim_a, self.trim_b = QDoubleSpinBox(), QDoubleSpinBox()
        cut = QHBoxLayout()
        length = float(draft.get('original_duration') or draft.get('source_duration') or draft.get('duration') or 1800)
        for key, control in [('clip_start',self.trim_a), ('clip_end',self.trim_b)]:
            control.setRange(0, length)
            control.setDecimals(3)
            control.setSingleStep(.1)
            control.setSuffix(' s')
            control.setValue(opts.get(key) or 0)
            control.setObjectName(key)
            cut.addWidget(control)
        self.trim_b.setSpecialValueText('Đến hết')
        self.fields.form.addRow('Giữ cảnh từ / đến',cut)
        hint = _label('Cắt theo giây trên video nguồn. Lời gốc được nhận từ cả tệp. Hãy kiểm tra lại nội dung cho đoạn đã chọn.')
        script.addWidget(hint)
        self.suggest = QPlainTextEdit()
        self.suggest.setObjectName('productSuggestion')
        self.suggest.setReadOnly(True)
        self.suggest.setMinimumHeight(65)
        self.suggest.setMaximumHeight(85)
        script.addWidget(self.suggest)
        self.keep_edits = QCheckBox('Giữ lời tôi đã sửa riêng cho bản này')
        self.keep_edits.setChecked('transcript_override' in opts)
        self.keep_edits.setVisible('transcript_override' in opts)
        script.addWidget(self.keep_edits)
        self.suggest_button = _action('useSuggestion', 'Đưa gợi ý vào ô sửa lời', 'text', self.use_suggestion)
        script.addWidget(self.suggest_button)
        self.fields.name.textChanged.connect(self.update_suggestion)
        self.fields.facts.textChanged.connect(self.update_suggestion)
        self.goal.currentIndexChanged.connect(self.update_suggestion)
        self.update_suggestion()
        script.addStretch()
        previous = self.tab('Lịch sử', 'history')
        history = r.get('history',{})
        self.block(previous, 'Đối chiếu trên máy', f"Đã kiểm tra {history.get('checked',0)} bản. Chưa đối chiếu được {history.get('skipped',0)} bản. So sánh này không dự báo quyết định của Shopee.")
        for hit in history.get('matches',[]):
            self.block(previous, f"{hit['channel']}  ·  {hit['name']}", hit['basis'] + ('  ·  Đã xuất' if hit['kind']=='export' else '  ·  Xem trước'))
        self.block(previous, 'Ghi chú của lần dựng', '\n\n'.join(draft.get('warnings',[])) or 'Không có ghi chú.')
        previous.addStretch()
        self.note = _label('Hãy xác minh cảnh quay, lời đọc, sản phẩm gắn kèm và quyền sử dụng âm thanh trước khi duyệt.')
        top.addWidget(self.note)
        row = QHBoxLayout()
        row.addWidget(_action('editProduct', 'Sửa sản phẩm và cảnh', 'edit', lambda: self.tabs.setCurrentIndex(3)))
        row.addStretch()
        row.addWidget(_action('closeReview', 'Đóng', 'close', self.reject))
        row.addWidget(_action('applyProduct', 'Dựng lại bản này', 'retry', self.apply_changes, True))
        top.addLayout(row)

    def block(self, layout, name, text):
        layout.addWidget(_label(name,True))
        layout.addWidget(_label(text))
        layout.addSpacing(5)

    def tab(self, name, symbol):
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(14,14,14,14)
        layout.setSpacing(8)
        view = QScrollArea()
        view.setWidgetResizable(True)
        view.setWidget(body)
        self.tabs.addTab(view, icon(symbol), name)
        return layout

    def changes(self):
        return {**self.fields.values(), 'channel_goal':self.goal.currentData(),
                'target_channel_id':self.target.currentData(), 'duration_policy':self.policy.currentData(),
                'clip_start':self.trim_a.value(), 'clip_end':self.trim_b.value()}

    def update_suggestion(self, *_):
        values = self.fields.values()
        name = values['product_name'] or (self.product.get('name','') if self.product.get('origin')=='sidecar' else '')
        product = {**values,'name':name,'facts':values['product_facts'],'warnings':[]}
        row = review_script(product, '', self.market, 'review' if self.goal.currentData()=='review' else 'guide')
        self.suggest.setPlainText(row.get('suggestion',''))
        self.suggest.setPlaceholderText('Nhập tên sản phẩm để nhận gợi ý.')
        self.suggest_button.setEnabled(bool(row.get('suggestion')))

    def use_suggestion(self):
        if self.fields.values() != {k: self.options.get(k, '') for k in self.fields.values()} or any(
                self.changes()[key] != self.options.get(key, default)
                for key,default in [('channel_goal','smart'), ('target_channel_id',''), ('duration_policy','keep'),
                                    ('clip_start',0),('clip_end',0)]):
            self.note.setText('Bạn đã thay đổi thiết lập. Bấm Dựng lại bản này để lưu thiết lập trước khi sửa lời riêng.')
            return
        self.request = ('suggest', self.suggest.toPlainText())
        self.accept()

    def apply_changes(self):
        opts = self.changes()
        if opts['clip_end'] and opts['clip_end']-opts['clip_start'] < .04:
            self.note.setText('Chọn thời điểm kết thúc sau điểm đầu ít nhất 0,04 giây.')
            return
        if opts['product_facts'] and not opts['product_name']:
            self.note.setText('Nhập tên sản phẩm đi cùng thông tin đã kiểm chứng.')
            return
        if opts['product_name']:
            try:
                read_product(self.draft['source'],opts)
            except ValueError as exc:
                self.note.setText(str(exc))
                return
        self.request = ('rebuild', opts, self.keep_edits.isChecked())
        self.accept()
