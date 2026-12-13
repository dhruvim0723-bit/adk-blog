import base64
from functools import wraps
from io import BytesIO
import pyotp
import qrcode
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from .forms import PostForm
from .models import Category, Comment, Post


def role_required(allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            user_role = getattr(getattr(request.user, 'profile', None), 'role', 'reader')
            if user_role not in allowed_roles and not request.user.is_superuser:
                return HttpResponseForbidden("You do not have permission to access this page.")
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def post_list(request):
    all_published = Post.objects.filter(status='published')
    categories = Category.objects.all()

    category_slug = request.GET.get('category')
    query = request.GET.get('q')
    show_all = request.GET.get('view') == 'all'

    posts = all_published
    if category_slug:
        posts = posts.filter(category__slug=category_slug)

    if query:
        posts = posts.filter(
            Q(title__icontains=query) | Q(content__icontains=query)
        )

    is_filtered_or_all = bool(category_slug or query or show_all)
    total_count = posts.count()
    page_obj = None

    if is_filtered_or_all:
        paginator = Paginator(posts, 6)
        page_number = request.GET.get('page')
        page_obj = paginator.get_page(page_number)
        display_posts = page_obj
    else:
        # Homepage shows 1 Featured + 3 Latest = 4 posts max
        display_posts = posts[:4]

    return render(request, 'blog/post_list.html', {
        'posts': display_posts,
        'page_obj': page_obj,
        'categories': categories,
        'selected_category': category_slug,
        'query': query,
        'show_all': show_all,
        'is_filtered_or_all': is_filtered_or_all,
        'total_count': total_count,
    })


def post_detail(request, slug):
    post = get_object_or_404(Post, slug=slug, status='published')
    comments = post.comments.filter(active=True)
    related_posts = Post.objects.filter(
        status='published',
        category=post.category
    ).exclude(id=post.id)[:3] if post.category else []

    is_liked = request.user.is_authenticated and post.likes.filter(id=request.user.id).exists()
    is_disliked = request.user.is_authenticated and post.dislikes.filter(id=request.user.id).exists()
    is_saved = request.user.is_authenticated and post.saved_by.filter(id=request.user.id).exists()

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        body = request.POST.get('body', '').strip()
        if name and email and body:
            Comment.objects.create(
                post=post,
                name=name,
                email=email,
                body=body
            )
            messages.success(request, "Your comment has been posted!")
            return redirect('post_detail', slug=post.slug)

    return render(request, 'blog/post_detail.html', {
        'post': post,
        'comments': comments,
        'related_posts': related_posts,
        'is_liked': is_liked,
        'is_disliked': is_disliked,
        'is_saved': is_saved,
    })


@login_required
def toggle_like(request, slug):
    if request.method == 'POST':
        post = get_object_or_404(Post, slug=slug, status='published')
        if post.likes.filter(id=request.user.id).exists():
            post.likes.remove(request.user)
        else:
            post.likes.add(request.user)
            post.dislikes.remove(request.user)
    return redirect('post_detail', slug=slug)


@login_required
def toggle_dislike(request, slug):
    if request.method == 'POST':
        post = get_object_or_404(Post, slug=slug, status='published')
        if post.dislikes.filter(id=request.user.id).exists():
            post.dislikes.remove(request.user)
        else:
            post.dislikes.add(request.user)
            post.likes.remove(request.user)
    return redirect('post_detail', slug=slug)


@login_required
def toggle_save(request, slug):
    if request.method == 'POST':
        post = get_object_or_404(Post, slug=slug, status='published')
        if post.saved_by.filter(id=request.user.id).exists():
            post.saved_by.remove(request.user)
            messages.info(request, "Removed from Saved Articles.")
        else:
            post.saved_by.add(request.user)
            messages.success(request, "Article saved to your bookmarks!")
    return redirect('post_detail', slug=slug)


@login_required
def saved_posts(request):
    posts = request.user.saved_posts.filter(status='published').order_by('-created_at')
    return render(request, 'blog/saved_posts.html', {'posts': posts})


@role_required(['author', 'admin'])
def post_create(request):
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            base_slug = slugify(post.title) or 'post'
            slug = base_slug
            counter = 1
            while Post.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            post.slug = slug
            post.save()
            messages.success(request, "Article saved successfully!")
            if post.status == 'published':
                return redirect('post_detail', slug=post.slug)
            return redirect('my_posts')
    else:
        form = PostForm()

    return render(request, 'blog/post_form.html', {
        'form': form,
        'form_title': 'Write a New Article',
    })


@role_required(['author', 'admin'])
def post_edit(request, slug):
    post = get_object_or_404(Post, slug=slug)
    user_role = getattr(getattr(request.user, 'profile', None), 'role', 'reader')
    if post.author != request.user and user_role != 'admin' and not request.user.is_superuser:
        return HttpResponseForbidden("You can only edit your own articles.")

    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            form.save()
            messages.success(request, "Article updated successfully!")
            if post.status == 'published':
                return redirect('post_detail', slug=post.slug)
            return redirect('my_posts')
    else:
        form = PostForm(instance=post)

    return render(request, 'blog/post_form.html', {
        'form': form,
        'form_title': 'Edit Article',
    })


@role_required(['author', 'admin'])
def post_delete(request, slug):
    post = get_object_or_404(Post, slug=slug)
    user_role = getattr(getattr(request.user, 'profile', None), 'role', 'reader')
    if post.author != request.user and user_role != 'admin' and not request.user.is_superuser:
        return HttpResponseForbidden("You can only delete your own articles.")

    if request.method == 'POST':
        title = post.title
        post.delete()
        messages.success(request, f'Article "{title}" has been deleted.')
        return redirect('my_posts')

    return render(request, 'blog/post_confirm_delete.html', {'post': post})


@role_required(['author', 'admin'])
def my_posts(request):
    user_role = getattr(getattr(request.user, 'profile', None), 'role', 'reader')
    if user_role == 'admin' or request.user.is_superuser:
        posts = Post.objects.all().order_by('-created_at')
    else:
        posts = Post.objects.filter(author=request.user).order_by('-created_at')

    return render(request, 'blog/my_posts.html', {'posts': posts})


@login_required
def profile_view(request):
    profile = request.user.profile
    published_count = Post.objects.filter(author=request.user, status='published').count()
    draft_count = Post.objects.filter(author=request.user, status='draft').count()
    saved_count = request.user.saved_posts.count()

    return render(request, 'blog/profile.html', {
        'profile': profile,
        'published_count': published_count,
        'draft_count': draft_count,
        'saved_count': saved_count,
    })


def register_view(request):
    if request.user.is_authenticated:
        return redirect('post_list')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            selected_role = request.POST.get('role', 'reader')
            if selected_role in ('reader', 'author'):
                user.profile.role = selected_role
                user.profile.save()
            login(request, user)
            messages.success(request, f"Welcome to ADK Blog, {user.username}!")
            return redirect('post_list')
    else:
        form = UserCreationForm()

    return render(request, 'blog/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('post_list')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        client_ip = request.META.get('REMOTE_ADDR', 'unknown')
        cache_key = f"login_attempts_{client_ip}_{username.lower()}"
        attempts = cache.get(cache_key, 0)

        if attempts >= 5:
            messages.error(request, "Too many failed login attempts. Please wait 5 minutes and try again.")
            return render(request, 'blog/login.html')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            cache.delete(cache_key)
            profile = getattr(user, 'profile', None)
            if profile and profile.two_factor_enabled and profile.totp_secret:
                request.session['pre_2fa_user_id'] = user.id
                return redirect('verify_2fa')
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect('post_list')
        else:
            attempts += 1
            cache.set(cache_key, attempts, timeout=300)
            remaining = max(0, 5 - attempts)
            messages.error(request, f"Invalid username or password. {remaining} attempt(s) left.")

    return render(request, 'blog/login.html')


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out securely.")
    return redirect('post_list')


@login_required
def setup_2fa_view(request):
    profile = request.user.profile

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'disable':
            profile.two_factor_enabled = False
            profile.totp_secret = None
            profile.save()
            messages.success(request, "Two-Factor Authentication has been disabled.")
            return redirect('setup_2fa')

        otp_code = request.POST.get('otp_code', '').strip()
        secret = request.session.get('temp_totp_secret')
        if secret and pyotp.TOTP(secret).verify(otp_code, valid_window=1):
            profile.totp_secret = secret
            profile.two_factor_enabled = True
            profile.save()
            request.session.pop('temp_totp_secret', None)
            messages.success(request, "2FA is now enabled on your account!")
            return redirect('setup_2fa')
        else:
            messages.error(request, "Invalid 6-digit code. Please check your authenticator app and try again.")

    qr_base64 = None
    secret = None
    if not profile.two_factor_enabled:
        secret = request.session.get('temp_totp_secret') or pyotp.random_base32()
        request.session['temp_totp_secret'] = secret
        totp_uri = pyotp.TOTP(secret).provisioning_uri(
            name=request.user.username,
            issuer_name="ADK Blog"
        )
        img = qrcode.make(totp_uri)
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        qr_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return render(request, 'blog/setup_2fa.html', {
        'two_factor_enabled': profile.two_factor_enabled,
        'qr_base64': qr_base64,
        'secret': secret,
    })


def verify_2fa_view(request):
    user_id = request.session.get('pre_2fa_user_id')
    if not user_id:
        return redirect('login')

    user = User.objects.filter(id=user_id).first()
    if not user or not getattr(user, 'profile', None):
        return redirect('login')

    if request.method == 'POST':
        otp_code = request.POST.get('otp_code', '').strip()
        totp = pyotp.TOTP(user.profile.totp_secret)
        if totp.verify(otp_code, valid_window=1):
            request.session.pop('pre_2fa_user_id', None)
            login(request, user)
            messages.success(request, f"2FA verified! Welcome back, {user.username}.")
            return redirect('post_list')
        else:
            messages.error(request, "Invalid or expired 6-digit code. Please try again.")

    return render(request, 'blog/verify_2fa.html')