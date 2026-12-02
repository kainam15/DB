<script setup>
import {ref,reactive,computed} from 'vue'
const session=ref(null), username=ref(''),password=ref(''),error=ref(''),notice=ref(''),tab=ref('books'),q=ref('')
const books=ref([]),copies=ref([]),loans=ref([]),categories=ref([]),readers=ref([]),rules=reactive({max_books:5,loan_days:30})
const book=reactive({isbn:'',title:'',author:'',publisher:'',category_id:1}),copy=reactive({book_id:1,barcode:'',location:''}),borrow=reactive({user_id:null,copy_id:null})
const isAdmin=computed(()=>session.value?.user.role==='admin')
const statusLabel={available:'在馆',borrowed:'借出',returned:'已归还',overdue:'逾期'}
async function api(path,method='GET',body){
 const headers={'Content-Type':'application/json'}
 if(session.value) headers.Authorization='Bearer '+session.value.token
 const res=await fetch('/api'+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)})
 const json=await res.json()
 if(!res.ok) throw new Error(typeof json.detail==='string'?json.detail:'请求失败，请检查输入')
 return json
}
async function action(fn){error.value='';notice.value='';try{await fn()}catch(e){error.value=e.message}}
async function refresh(){
 const [b,c,l,g,r]=await Promise.all([api('/books?q='+encodeURIComponent(q.value)),api('/copies'),api('/loans'),api('/categories'),api('/rules')])
 books.value=b;copies.value=c;loans.value=l;categories.value=g;Object.assign(rules,r)
 if(isAdmin.value){readers.value=await api('/readers');if(!borrow.user_id)borrow.user_id=readers.value[0]?.id}
}
function login(){action(async()=>{session.value=await api('/login','POST',{username:username.value,password:password.value});password.value='';tab.value='books';await refresh()})}
function logout(){session.value=null;password.value='';error.value='';notice.value='';q.value='';books.value=[];copies.value=[];loans.value=[];readers.value=[];borrow.user_id=null;borrow.copy_id=null}
function saveBook(){action(async()=>{await api('/books','POST',book);Object.assign(book,{isbn:'',title:'',author:'',publisher:''});await refresh();notice.value='图书已入库'})}
function saveCopy(){action(async()=>{await api('/copies','POST',copy);copy.barcode='';copy.location='';await refresh();notice.value='馆藏已添加'})}
function lend(){action(async()=>{await api('/loans','POST',borrow);borrow.copy_id=null;await refresh();notice.value='借阅成功'})}
function giveBack(id){action(async()=>{await api('/loans/'+id+'/return','POST');await refresh();notice.value='归还成功'})}
function saveRules(){action(async()=>{await api('/rules','PUT',rules);await refresh();notice.value='借阅规则已更新'})}
function date(v){return v?String(v).replace('T',' ').slice(0,16):'—'}
</script>
<template>
 <div v-if="!session" class="login"><section class="login-card"><p class="eyebrow">LIBRARY / MVP</p><h1>校园图书借阅管理系统</h1><p class="muted">登录后查询馆藏和借阅记录。</p><form @submit.prevent="login"><label>用户名<input v-model="username" required autocomplete="username"></label><label>密码<input v-model="password" required type="password" autocomplete="current-password"></label><button>登录</button></form><p class="error" v-if="error">{{error}}</p><p class="muted">本地演示：admin 或 student / demo1234</p></section></div>
 <div v-else class="layout">
 <aside><div class="brand">图书馆 <small>LIBRARY</small></div><nav><button :class="{selected:tab==='books'}" @click="tab='books'">图书检索</button><button :class="{selected:tab==='loans'}" @click="tab='loans'">借阅记录</button><template v-if="isAdmin"><button :class="{selected:tab==='manage'}" @click="tab='manage'">图书与馆藏</button><button :class="{selected:tab==='borrow'}" @click="tab='borrow'">办理借还</button><button :class="{selected:tab==='rules'}" @click="tab='rules'">借阅规则</button></template></nav><div class="account">{{session.user.name}}<small>{{isAdmin?'管理员':'读者'}}</small><button class="ghost" @click="logout">退出登录</button></div></aside>
 <main><header><div><p class="eyebrow">校园图书馆 / 管理工作台</p><h1>{{{books:'图书检索',loans:'借阅记录',manage:'图书与馆藏',borrow:'办理借还',rules:'借阅规则'}[tab]}}</h1></div><button class="ghost" @click="action(refresh)">刷新数据</button></header>
 <p v-if="error" class="error" role="alert">{{error}}</p><p v-if="notice" class="notice" role="status">{{notice}}</p>
 <section v-if="tab==='books'"><form class="toolbar" @submit.prevent="action(refresh)"><input v-model="q" placeholder="搜索书名、作者、ISBN"><button>搜索</button></form><div class="table-wrap"><table><thead><tr><th>书名 / ISBN</th><th>作者</th><th>分类</th><th>可借 / 馆藏</th></tr></thead><tbody><tr v-for="b in books" :key="b.id"><td><strong>{{b.title}}</strong><small>{{b.isbn}}</small></td><td>{{b.author}}</td><td>{{b.category}}</td><td>{{b.available}} / {{b.total}}</td></tr><tr v-if="!books.length"><td colspan="4">暂无匹配图书</td></tr></tbody></table></div></section>
 <section v-if="tab==='manage'&&isAdmin"><div class="panels"><form class="panel" @submit.prevent="saveBook"><h2>添加图书</h2><label>ISBN<input v-model="book.isbn" required></label><label>书名<input v-model="book.title" required></label><label>作者<input v-model="book.author" required></label><label>出版社<input v-model="book.publisher"></label><label>分类<select v-model.number="book.category_id"><option v-for="c in categories" :key="c.id" :value="c.id">{{c.name}}</option></select></label><button>保存图书</button></form><form class="panel" @submit.prevent="saveCopy"><h2>添加实体馆藏</h2><label>所属图书<select v-model.number="copy.book_id"><option v-for="b in books" :key="b.id" :value="b.id">{{b.title}}</option></select></label><label>馆藏编号<input v-model="copy.barcode" required></label><label>存放位置<input v-model="copy.location" required></label><button>保存馆藏</button></form></div><h2>馆藏列表</h2><div class="table-wrap"><table><thead><tr><th>馆藏编号</th><th>图书</th><th>位置</th><th>状态</th></tr></thead><tbody><tr v-for="c in copies" :key="c.id"><td>{{c.barcode}}</td><td>{{c.title}}</td><td>{{c.location}}</td><td><span class="status" :data-status="c.status">{{statusLabel[c.status]}}</span></td></tr></tbody></table></div></section>
 <section v-if="tab==='borrow'&&isAdmin"><form class="panel toolbar" @submit.prevent="lend"><label>读者<select v-model.number="borrow.user_id" required><option v-for="r in readers" :key="r.id" :value="r.id">{{r.name}}（{{r.username}}）</option></select></label><label>可借馆藏<select v-model.number="borrow.copy_id" required><option :value="null" disabled>请选择</option><option v-for="c in copies.filter(c=>c.status==='available')" :key="c.id" :value="c.id">{{c.barcode}} · {{c.title}}</option></select></label><button>办理借书</button></form><p class="muted">每人最多 {{rules.max_books}} 本，借期 {{rules.loan_days}} 天。归还请在下方操作。</p></section>
 <section v-if="tab==='loans'||tab==='borrow'"><div class="table-wrap"><table><thead><tr><th>图书 / 馆藏</th><th>读者</th><th>借出</th><th>应还</th><th>实还</th><th>状态</th><th v-if="isAdmin">操作</th></tr></thead><tbody><tr v-for="l in loans" :key="l.id"><td><strong>{{l.title}}</strong><small>{{l.barcode}}</small></td><td>{{l.reader}}</td><td>{{date(l.borrowed_at)}}</td><td>{{date(l.due_at)}}</td><td>{{date(l.returned_at)}}</td><td><span class="status" :data-status="l.status">{{statusLabel[l.status]}}</span></td><td v-if="isAdmin"><button v-if="!l.returned_at" class="ghost" @click="giveBack(l.id)">归还</button><span v-else>—</span></td></tr><tr v-if="!loans.length"><td :colspan="isAdmin?7:6">暂无借阅记录</td></tr></tbody></table></div></section>
 <section v-if="tab==='rules'&&isAdmin"><form class="panel rules" @submit.prevent="saveRules"><label>每人最大借阅数量<input v-model.number="rules.max_books" type="number" min="1" max="100" required></label><label>借阅期限（天）<input v-model.number="rules.loan_days" type="number" min="1" max="365" required></label><button>保存规则</button><p class="muted">新规则对后续借阅生效，既有借阅记录的应还日期不变。</p></form></section>
 </main></div>
</template>
