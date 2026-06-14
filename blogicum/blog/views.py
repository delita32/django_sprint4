from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserChangeForm
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from blog.models import Category, Comment, Post

User = get_user_model()
POSTS_PER_PAGE = 10


class PostForm(forms.ModelForm):
    pub_date = forms.DateTimeField(
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M',
        ),
        input_formats=('%Y-%m-%dT%H:%M',),
        label='Дата и время публикации',
    )

    class Meta:
        model = Post
        fields = ('title', 'text', 'pub_date', 'location', 'category', 'image')


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ('text',)
        widgets = {
            'text': forms.Textarea(attrs={'rows': 3}),
        }


class UserEditForm(UserChangeForm):
    password = None

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')


def get_published_posts():
    return Post.objects.filter(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True,
    )


def get_post_queryset():
    return Post.objects.select_related(
        'category',
        'location',
        'author',
    ).annotate(comment_count=Count('comments')).order_by('-pub_date')


def paginate(request, posts):
    paginator = Paginator(posts, POSTS_PER_PAGE)
    page_number = request.GET.get('page')
    return paginator.get_page(page_number)


def index(request):
    posts = get_published_posts().select_related(
        'category',
        'location',
        'author',
    ).annotate(comment_count=Count('comments')).order_by('-pub_date')
    context = {'page_obj': paginate(request, posts)}
    return render(request, 'blog/index.html', context)


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category,
        slug=category_slug,
        is_published=True,
    )
    posts = get_published_posts().filter(category=category).select_related(
        'category',
        'location',
        'author',
    ).annotate(comment_count=Count('comments')).order_by('-pub_date')
    context = {
        'category': category,
        'page_obj': paginate(request, posts),
    }
    return render(request, 'blog/category.html', context)


def post_detail(request, id):
    post = get_object_or_404(
        Post.objects.select_related('category', 'location', 'author'),
        id=id,
    )
    if request.user != post.author:
        post = get_object_or_404(
            get_published_posts().select_related(
                'category',
                'location',
                'author',
            ),
            id=id,
        )
    context = {
        'post': post,
        'comments': post.comments.select_related('author'),
        'form': CommentForm(),
    }
    return render(request, 'blog/detail.html', context)


@login_required
def create_post(request):
    form = PostForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', id=post_id)

    form = PostForm(
        request.POST or None,
        request.FILES or None,
        instance=post,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', id=post_id)
    return render(request, 'blog/create.html', {'form': form, 'post': post})


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', id=post_id)

    form = PostForm(instance=post)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:index')
    return render(request, 'blog/create.html', {'form': form, 'post': post})


def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    posts = get_post_queryset().filter(author=profile_user)
    if request.user != profile_user:
        posts = posts.filter(
            is_published=True,
            pub_date__lte=timezone.now(),
            category__is_published=True,
        )
    context = {
        'profile': profile_user,
        'page_obj': paginate(request, posts),
    }
    return render(request, 'blog/profile.html', context)


@login_required
def edit_profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    if request.user != profile_user:
        return redirect('blog:profile', username=username)

    form = UserEditForm(request.POST or None, instance=profile_user)
    if form.is_valid():
        form.save()
        return redirect('blog:profile', username=profile_user.username)
    context = {'form': form, 'profile': profile_user}
    return render(request, 'blog/edit_profile.html', context)


@login_required
def add_comment(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    form = CommentForm(request.POST or None)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
    return redirect('blog:post_detail', id=post_id)


@login_required
def edit_comment(request, post_id, comment_id):
    comment = get_object_or_404(Comment, id=comment_id, post_id=post_id)
    if comment.author != request.user:
        raise Http404('Комментарий не найден')

    form = CommentForm(request.POST or None, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', id=post_id)
    context = {'form': form, 'comment': comment, 'post': comment.post}
    return render(request, 'blog/comment.html', context)


@login_required
def delete_comment(request, post_id, comment_id):
    comment = get_object_or_404(Comment, id=comment_id, post_id=post_id)
    if comment.author != request.user:
        raise Http404('Комментарий не найден')

    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', id=post_id)
    context = {'comment': comment, 'post': comment.post}
    return render(request, 'blog/comment.html', context)
